"""Make the wait for a shared resource visible: how often, how long, and how many wait now.

A pool that is too small does not fail. It makes its callers wait, and that time shows up as "the
query was slow". Here each acquisition records how long it waited, zeros included, and creating a
new member is recorded separately: waiting asks for a larger pool, slow creation for a warmer one.
"""

from __future__ import annotations

import math
import threading
import time
from bisect import bisect_left
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")

#: Upper bounds of the histogram in seconds. A last bucket takes everything above.
BOUNDS = (0.0001, 0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0)


class PoolTimeout(TimeoutError):
    """No member of the pool became free in time."""


@dataclass(frozen=True)
class WaitSummary:
    """``buckets`` pairs an upper bound in seconds with the number of waits up to it."""

    count: int
    total: float
    longest: float
    in_progress: int
    buckets: tuple[tuple[float, int], ...]

    @property
    def mean(self) -> float | None:
        return self.total / self.count if self.count else None


class WaitTimer:
    """A histogram of waits, safe for threads. Wrap any blocking step in :meth:`waiting`."""

    def __init__(
        self,
        *,
        bounds: Sequence[float] = BOUNDS,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if not bounds or list(bounds) != sorted(set(bounds)):
            raise ValueError("bounds must increase")
        self._bounds, self._clock = tuple(bounds), clock
        self._counts = [0] * (len(self._bounds) + 1)
        self._total = self._longest = 0.0
        self._in_progress = 0
        self._lock = threading.Lock()

    @contextmanager
    def waiting(self) -> Iterator[None]:
        """Record the time spent inside, also when it ends with an exception."""
        with self._lock:
            self._in_progress += 1
        start = self._clock()
        try:
            yield
        finally:
            seconds = self._clock() - start
            with self._lock:
                self._in_progress -= 1
                self._add(seconds)

    def record(self, seconds: float) -> None:
        """Add a wait that was measured elsewhere."""
        with self._lock:
            self._add(seconds)

    def _add(self, seconds: float) -> None:
        seconds = max(0.0, seconds)
        self._counts[bisect_left(self._bounds, seconds)] += 1
        self._total += seconds
        self._longest = max(self._longest, seconds)

    def summary(self) -> WaitSummary:
        with self._lock:
            buckets = tuple(zip((*self._bounds, math.inf), self._counts, strict=True))
            return WaitSummary(
                sum(self._counts), self._total, self._longest, self._in_progress, buckets
            )


class InstrumentedPool(Generic[T]):
    """At most ``size`` members, made by ``create`` when first needed and then reused.

    ``waits`` records every acquisition, with zero when a member or a place was free. ``creations``
    records how long ``create`` took. Safe for threads. Members are not checked for health.
    """

    def __init__(
        self,
        create: Callable[[], T],
        size: int,
        *,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        self._create, self._size, self._clock = create, size, clock
        self._idle: list[T] = []
        self._made = 0
        self._changed = threading.Condition()
        self.waits = WaitTimer(clock=clock)
        self.creations = WaitTimer(clock=clock)

    @contextmanager
    def member(self, timeout: float | None = None) -> Iterator[T]:
        """Lend a member for the length of the block. :class:`PoolTimeout` if none gets free.

        If ``create`` raises, its place is free again and the exception passes through.
        """
        item = self._take(timeout)
        try:
            yield item
        finally:
            with self._changed:
                self._idle.append(item)
                self._changed.notify()

    def _take(self, timeout: float | None) -> T:
        with self.waits.waiting(), self._changed:
            free = self._changed.wait_for(lambda: self._idle or self._made < self._size, timeout)
            if not free:
                raise PoolTimeout(f"no member of {self._size} was free within {timeout} s")
            if self._idle:
                return self._idle.pop()
            self._made += 1
        try:
            with self.creations.waiting():  # outside the lock: others may go on meanwhile
                return self._create()
        except BaseException:
            with self._changed:
                self._made -= 1
                self._changed.notify()
            raise
