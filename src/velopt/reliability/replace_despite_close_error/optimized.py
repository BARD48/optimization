"""A helper that is renewed now and then, and whose replacement nothing can block.

A connection, a renderer or a child process is replaced after some uses, after some time or when it
broke. Written as "close, then open", one error or hang while closing the dead one means that the
new one is never opened, and every later job fails. Here the old one is detached first, closed as
well as it can be under a time limit, and the new one is opened in any case.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Generic, Self, TypeVar

H = TypeVar("H")
T = TypeVar("T")


class HelperUnavailable(RuntimeError):
    """No helper could be opened. The work was not started."""


@dataclass(frozen=True)
class RenewalFailure:
    """``what``: ``open``, ``close``, ``close timed out``, ``kill`` or ``abandoned``."""

    what: str
    detail: str


class RenewingHelper(Generic[H]):
    """Runs work on one helper at a time and renews the helper.

    It is replaced before a call once it has done ``max_uses`` jobs or is ``max_age`` seconds old,
    after :meth:`renew`, and after an error for which ``broken`` is true. That error reaches the
    caller, whose work is thus given back to it; nothing is repeated here.

    ``close`` runs in a thread of its own and is waited for ``close_timeout`` seconds. After that,
    ``kill`` (which must not block) is called and the replacement goes ahead. While one close
    still hangs, a further old helper is only killed, so at most one helper is ever closing. A
    helper that must be closed by the thread that made it does not fit here.

    After ``open`` failed, calls raise :class:`HelperUnavailable` without trying for
    ``open_pause`` seconds. Thread-safe; jobs run one after another.
    """

    def __init__(
        self,
        open: Callable[[], H],
        close: Callable[[H], object],
        *,
        kill: Callable[[H], object] | None = None,
        broken: Callable[[BaseException], bool] = lambda error: False,
        max_uses: int | None = None,
        max_age: float | None = None,
        close_timeout: float = 5.0,
        open_pause: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (max_uses is not None and max_uses < 1) or (max_age is not None and max_age <= 0):
            raise ValueError("max_uses must be at least 1 and max_age positive")
        if close_timeout < 0 or open_pause < 0:
            raise ValueError("close_timeout and open_pause must not be negative")
        self._open, self._close, self._kill, self._broken = open, close, kill, broken
        self._max_uses, self._max_age = max_uses, max_age
        self._close_timeout, self._open_pause = close_timeout, open_pause
        self._clock = clock
        self._lock = threading.Lock()
        self._helper: H | None = None
        self._uses = 0
        self._born = 0.0
        self._stale = False
        self._no_open_before = float("-inf")
        self._closing: threading.Thread | None = None
        self._closed = False
        #: How many helpers were opened.
        self.opened = 0
        #: The last failures of opening and closing, oldest first.
        self.failures: deque[RenewalFailure] = deque(maxlen=20)

    def call(self, work: Callable[[H], T]) -> T:
        """``work(helper)``. Raises :class:`HelperUnavailable` if there is no helper to give."""
        with self._lock:
            if self._closed:
                raise RuntimeError("closed")
            if self._helper is not None and self._due():
                self._discard()
            helper = self._helper if self._helper is not None else self._start()
            self._uses += 1
            try:
                return work(helper)
            except BaseException as error:
                if self._broken(error):
                    self._stale = True
                raise

    def renew(self) -> None:
        """Replace the helper before the next call."""
        with self._lock:
            self._stale = True

    def close(self) -> None:
        """Close the helper, waiting at most ``close_timeout``. Safe to call more than once."""
        with self._lock:
            self._closed = True
            if self._helper is not None:
                self._discard()
            if self._closing is not None:
                self._closing.join(self._close_timeout)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def _due(self) -> bool:
        return (
            self._stale
            or (self._max_uses is not None and self._uses >= self._max_uses)
            or (self._max_age is not None and self._clock() - self._born >= self._max_age)
        )

    def _start(self) -> H:
        if self._clock() < self._no_open_before:
            raise HelperUnavailable("opening failed a moment ago")
        try:
            helper = self._open()
        except Exception as error:
            self._no_open_before = self._clock() + self._open_pause
            self._record("open", error)
            raise HelperUnavailable("the helper could not be opened") from error
        self._helper, self._uses, self._born, self._stale = helper, 0, self._clock(), False
        self.opened += 1
        return helper

    def _discard(self) -> None:
        old, self._helper = self._helper, None
        assert old is not None
        if self._closing is not None and self._closing.is_alive():
            self._force(old, "an earlier close still hangs")
            return
        closer = self._closing = threading.Thread(
            target=self._close_quietly, args=(old,), daemon=True, name="close-helper"
        )
        closer.start()
        closer.join(self._close_timeout)
        if closer.is_alive():
            self.failures.append(
                RenewalFailure("close timed out", f"after {self._close_timeout:g} s")
            )
            self._force(old, "close did not return")
            closer.join(min(self._close_timeout, 0.1))  # killing often lets close return

    def _close_quietly(self, old: H) -> None:
        try:
            self._close(old)
        except Exception as error:
            self._record("close", error)

    def _force(self, old: H, why: str) -> None:
        if self._kill is None:
            self.failures.append(RenewalFailure("abandoned", why))
            return
        try:
            self._kill(old)
        except Exception as error:
            self._record("kill", error)

    def _record(self, what: str, error: Exception) -> None:
        # The text only: a kept exception would hold the helper alive through its traceback.
        self.failures.append(RenewalFailure(what, f"{type(error).__name__}: {error}"))
