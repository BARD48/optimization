"""Counters that are added up in memory and written in batches.

"One more view of page 7" is a tiny change with the price of a whole transaction. Changes to the
same key can be added before they are written, so many events become few rows, written by one
thread every now and then. The price is said openly: what was not written yet is lost in a crash.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Hashable, Mapping
from types import MappingProxyType
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)

_logger = logging.getLogger(__name__)


class WriteBehindFull(RuntimeError):
    """Writing has failed for so long that there is no room for another key."""


class WriteBehind(Generic[K]):
    """Adds up amounts for each key and hands the sums to ``write``.

    ``write`` gets a read-only mapping of key to sum. It must store all of it or raise and store
    nothing: a transaction. It is called by one thread at a time, after ``interval`` seconds or
    ``max_events`` additions, whichever comes first, and by :meth:`close`. If it raises, the sums go
    back into memory and the next interval tries again.

    **What a crash costs**: the additions since the last successful write, which is at most one
    interval or ``max_events`` of them, plus those that came during a write. Without a crash,
    every addition is written exactly once.

    Thread-safe. ``add`` never waits for ``write``. Use it as a context manager, or call ``close``.
    """

    def __init__(
        self,
        write: Callable[[Mapping[K, float]], object],
        *,
        interval: float = 1.0,
        max_events: int = 1000,
        max_keys: int = 100_000,
    ) -> None:
        if interval <= 0 or max_events < 1 or max_keys < 1:
            raise ValueError("interval, max_events and max_keys must be above 0")
        self._write, self._interval = write, interval
        self._max_events, self._max_keys = max_events, max_keys
        self._lock, self._writing = threading.Lock(), threading.Lock()
        self._sums: dict[K, float] = {}
        self._events = 0
        self._closed = False
        self._last_error: Exception | None = None
        self._wake = threading.Event()
        self._thread = threading.Thread(target=self._work, name="write behind", daemon=True)
        self._thread.start()

    def add(self, key: K, amount: float = 1) -> None:
        """Add to the sum of ``key``.

        Raises :class:`WriteBehindFull` for a new key when ``max_keys`` are waiting, and
        ``RuntimeError`` after :meth:`close`.
        """
        with self._lock:
            if self._closed:
                raise RuntimeError("closed: this would never be written")
            if key not in self._sums and len(self._sums) >= self._max_keys:
                raise WriteBehindFull(f"{len(self._sums)} keys are waiting to be written")
            self._sums[key] = self._sums.get(key, 0) + amount
            self._events += 1
            # While writing fails, only the interval tries again, not every further event.
            due = self._events >= self._max_events and self._last_error is None
        if due:
            self._wake.set()

    @property
    def waiting(self) -> dict[K, float]:
        """A copy of the sums that are not written yet."""
        with self._lock:
            return dict(self._sums)

    @property
    def last_error(self) -> Exception | None:
        """Why the latest write failed; ``None`` if it did not."""
        return self._last_error

    def flush(self) -> None:
        """Write now, in this thread. An error of ``write`` is raised here; nothing is lost."""
        with self._writing:
            with self._lock:
                batch, self._sums, self._events = self._sums, {}, 0
            if not batch:
                return
            try:
                self._write(MappingProxyType(batch))
            except BaseException as error:
                with self._lock:
                    for key, amount in self._sums.items():  # added in the meantime
                        batch[key] = batch.get(key, 0) + amount
                    self._sums = batch
                if isinstance(error, Exception):
                    self._last_error = error.with_traceback(None)
                raise
            self._last_error = None

    def close(self, timeout: float = 30.0) -> None:
        """Take no more, end the thread and write the rest.

        An error of this last write is raised, and ``waiting`` still holds the sums: call ``close``
        again, or save them elsewhere. ``TimeoutError`` if a write has not ended after ``timeout``.
        """
        with self._lock:
            self._closed = True
        self._wake.set()
        self._thread.join(timeout)
        if self._thread.is_alive():
            raise TimeoutError("a write is still going on")
        self.flush()

    def __enter__(self) -> WriteBehind[K]:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _work(self) -> None:
        while True:
            self._wake.wait(self._interval)
            self._wake.clear()
            if self._closed:
                return  # ``close`` writes the rest, so that its error has somebody to go to
            try:
                self.flush()
            except Exception as error:
                _logger.warning("write failed, will try again: %s", type(error).__name__)
