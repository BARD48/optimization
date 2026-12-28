"""Run a new function in the shadow of the old one and compare the two.

The caller always gets what the old function returns or raises. For a sample of the calls the new
one runs afterwards in a thread of its own, and nothing that happens there reaches the caller.
"""

from __future__ import annotations

import copy
import inspect
import operator
import random
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from queue import SimpleQueue
from typing import Any, Generic, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


@dataclass(frozen=True)
class ShadowCounts:
    """``dropped`` calls were chosen but the thread was busy.

    ``errors`` are those of ``snapshot``, ``equal``, ``on_difference`` and ``now``. An error of the
    new function is not one of them but a result, which is compared like any other.
    """

    calls: int = 0
    compared: int = 0
    different: int = 0
    dropped: int = 0
    errors: int = 0


@dataclass(frozen=True)
class ShadowDifference:
    """One call with two outcomes, each the value returned or the exception raised.

    The arguments are copies, as the new function left them.
    """

    args: tuple[Any, ...]
    kwargs: dict[str, Any]
    old: object
    new: object


@dataclass(frozen=True)
class _Outcome:
    result: Any
    raised: bool


class ShadowRunner(Generic[P, R]):
    """Call it instead of ``old``. Until the date ``until`` it tries ``new`` on some of the calls.

    ``sample`` is the share of calls to compare. At most ``max_pending`` of them wait or run; above
    that they are dropped. ``snapshot`` copies arguments and result, because the old function or
    the caller may change them before the comparison. Two exceptions are equal if their types are.
    """

    def __init__(
        self,
        old: Callable[P, R],
        new: Callable[P, R],
        *,
        until: datetime,
        sample: float = 0.01,
        max_pending: int = 8,
        equal: Callable[[Any, Any], bool] = operator.eq,
        on_difference: Callable[[ShadowDifference], object] | None = None,
        snapshot: Callable[[Any], Any] = copy.deepcopy,
        seed: int | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if inspect.iscoroutinefunction(old) or inspect.iscoroutinefunction(new):
            raise TypeError("coroutine functions cannot run in the shadow thread")
        if until.tzinfo is None:
            raise ValueError("until needs a time zone")
        if not 0 <= sample <= 1 or max_pending < 1:
            raise ValueError("a sample from 0 to 1 and a max_pending of at least 1 are needed")
        self._old, self._new, self._until, self._now = old, new, until, now
        self._sample, self._random, self._max_pending = sample, random.Random(seed), max_pending
        self._equal, self._on_difference, self._snapshot = equal, on_difference, snapshot
        self._lock = threading.Lock()
        self._counts = ShadowCounts()
        self._pending, self._closed = 0, False
        self._work: SimpleQueue[tuple[Any, Any, _Outcome] | None] = SimpleQueue()
        self._thread = threading.Thread(target=self._compare_all, name="shadow", daemon=True)
        self._thread.start()

    @property
    def counts(self) -> ShadowCounts:
        return self._counts

    def _count(self, *names: str) -> None:
        with self._lock:
            more = {name: getattr(self._counts, name) + 1 for name in names}
            self._counts = replace(self._counts, **more)

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        self._count("calls")
        inputs = self._inputs_to_compare(args, kwargs)
        try:
            result = self._old(*args, **kwargs)
        except Exception as error:
            if inputs is not None:
                self._hand_over(inputs, error, raised=True)
            raise
        if inputs is not None:
            self._hand_over(inputs, result, raised=False)
        return result

    def _inputs_to_compare(self, args: Any, kwargs: Any) -> tuple[Any, Any] | None:
        if self._closed or self._random.random() >= self._sample:
            return None
        try:
            if self._now() >= self._until:
                return None
            if self._pending >= self._max_pending:  # Then the copy would be for nothing.
                self._count("dropped")
                return None
            copied: tuple[Any, Any] = self._snapshot((args, kwargs))
        except Exception:
            self._count("errors")
            return None
        return copied

    def _hand_over(self, inputs: tuple[Any, Any], result: object, *, raised: bool) -> None:
        try:
            outcome = _Outcome(result if raised else self._snapshot(result), raised)
        except Exception:
            self._count("errors")
            return
        with self._lock:
            accepted = not self._closed and self._pending < self._max_pending
            if accepted:
                self._pending += 1
                self._work.put((*inputs, outcome))
        if not accepted:
            self._count("dropped")

    def _compare_all(self) -> None:
        while (work := self._work.get()) is not None:
            try:
                self._compare(*work)
            except BaseException:  # This thread must outlive whatever the functions raise.
                self._count("errors")
            finally:
                del work
                with self._lock:
                    self._pending -= 1

    def _compare(self, args: tuple[Any, ...], kwargs: dict[str, Any], old: _Outcome) -> None:
        try:
            new = _Outcome(self._new(*args, **kwargs), raised=False)
        except BaseException as error:
            new = _Outcome(error, raised=True)
        if old.raised or new.raised:
            same = old.raised is new.raised and type(old.result) is type(new.result)
        else:
            same = bool(self._equal(old.result, new.result))
        self._count("compared", *([] if same else ["different"]))
        if not same and self._on_difference is not None:
            self._on_difference(ShadowDifference(args, kwargs, old.result, new.result))

    def close(self, wait: float = 5.0) -> bool:
        """End the comparisons; calls go to the old function only from now on.

        Those already accepted are still made. False if that took longer than ``wait`` seconds.
        """
        with self._lock:
            if not self._closed:
                self._closed = True
                self._work.put(None)
        if threading.current_thread() is not self._thread:  # on_difference may close it, too.
            self._thread.join(wait)
        return not self._thread.is_alive()

    def __enter__(self) -> ShadowRunner[P, R]:
        return self

    def __exit__(self, *error: object) -> None:
        self.close()
