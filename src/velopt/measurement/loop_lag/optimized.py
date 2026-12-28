"""Measure how late an event loop is, by asking it for a callback again and again.

A coroutine that computes or blocks holds up every other one, but each request only sees its own
time, and the mean of many requests hides the few that waited. A small callback that is due at a
known moment cannot be fooled: however long it comes too late, the loop was busy that long.
"""

from __future__ import annotations

import asyncio
import math
import time
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass

#: Upper bounds of the histogram, in seconds. A last bucket takes everything above.
BOUNDS = (0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)


@dataclass(frozen=True)
class LagSummary:
    """Lateness in seconds. ``buckets`` pairs an upper bound with the beats up to it."""

    beats: int
    worst: float
    total: float
    buckets: tuple[tuple[float, int], ...]

    @property
    def mean(self) -> float | None:
        return self.total / self.beats if self.beats else None


class LoopLagProbe:
    """Records the lateness of a callback that repeats every ``interval`` seconds.

    Use it as ``async with LoopLagProbe() as probe:`` or call :meth:`start` inside the running loop
    and :meth:`stop` later. It belongs to one event loop and is not thread-safe. ``clock`` counts
    seconds; loop clocks move in coarse steps on some systems, so it is not the loop's own.
    """

    def __init__(
        self,
        interval: float = 0.05,
        *,
        bounds: Sequence[float] = BOUNDS,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if interval <= 0:
            raise ValueError("interval must be positive")
        if not bounds or list(bounds) != sorted(set(bounds)):
            raise ValueError("bounds must increase")
        self._interval, self._bounds, self._clock = interval, tuple(bounds), clock
        self._counts = [0] * (len(self._bounds) + 1)
        self._worst = self._total = self._due = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._next: asyncio.TimerHandle | None = None

    def start(self) -> None:
        """Begin in the running event loop. ``RuntimeError`` if there is none, or if it runs."""
        if self._next is not None:
            raise RuntimeError("the probe is already running")
        self._loop = asyncio.get_running_loop()
        self._schedule(self._loop)

    def stop(self) -> LagSummary:
        """End the callbacks and return the summary. A stall that lasts until now still counts."""
        if self._next is not None:
            self._next.cancel()
            self._next = None
            if self._clock() > self._due:
                self._record()
        return self.summary()

    def summary(self) -> LagSummary:
        """What has been seen so far; the probe goes on."""
        bounds = (*self._bounds, math.inf)
        return LagSummary(
            beats=sum(self._counts),
            worst=self._worst,
            total=self._total,
            buckets=tuple(zip(bounds, self._counts, strict=True)),
        )

    def _schedule(self, loop: asyncio.AbstractEventLoop) -> None:
        self._due = self._clock() + self._interval
        self._next = loop.call_later(self._interval, self._beat, loop)

    def _beat(self, loop: asyncio.AbstractEventLoop) -> None:
        self._record()
        self._schedule(loop)

    def _record(self) -> None:
        late = max(0.0, self._clock() - self._due)
        self._counts[bisect_left(self._bounds, late)] += 1
        self._total += late
        self._worst = max(self._worst, late)

    async def __aenter__(self) -> LoopLagProbe:
        self.start()
        return self

    async def __aexit__(self, *error: object) -> None:
        self.stop()
