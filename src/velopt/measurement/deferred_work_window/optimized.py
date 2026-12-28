"""Measure what an operation costs including the work that begins after it has returned.

A call that hands its writes to a buffer looks cheap; the flush a moment later is the bill. The
same goes for garbage collectors, index updates and background tasks. Here the counter is read for
a while after the call as well, in slices, next to an equally long stretch in which nothing was
done. What idling uses is taken off, and if the last slices are still busy, the window was too
short and there is no cost.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class SettledCost(Generic[T]):
    """What one operation used, in the unit of the counter, without the idle use.

    ``during`` was used before the call returned and ``later`` in the window after it. ``slices``
    holds the use in each slice of that window, idle use included, and ``idle_slices`` the same
    for the reference. ``settled`` is ``False`` if work was still going on at the end.
    """

    result: T
    during: float
    later: float
    settled: bool
    slices: tuple[float, ...]
    idle_slices: tuple[float, ...]
    reason: str = ""

    @property
    def cost(self) -> float | None:
        """All of it, or ``None`` if the window was too short. ``during + later`` is then a part."""
        return self.during + self.later if self.settled else None


def settled_cost(
    run: Callable[[], T],
    read: Callable[[], float],
    *,
    window: float,
    slices: int = 10,
    quiet: int = 2,
    tolerance: float = 0.0,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], object] = time.sleep,
) -> SettledCost[T]:
    """Read the counter over an idle window, then over ``run()`` and an equal window after it.

    ``read`` returns a counter that only grows, such as processor seconds, bytes written or
    requests sent. The window has ``slices`` parts; the last ``quiet`` of them must not use more
    than the busiest idle slice plus ``tolerance``, or the operation has not settled.

    The system must be idle when this is called. Takes twice ``window`` plus the time of ``run``,
    whose errors are passed on. Raises ``ValueError`` if the counter goes backwards.
    """
    if not window > 0 or not 1 <= quiet <= slices or tolerance < 0:
        raise ValueError("window must be above 0, quiet from 1 to slices, tolerance not negative")

    def grown(before: float) -> tuple[float, float]:
        now = read()
        if now < before:
            raise ValueError(f"the counter went back from {before:g} to {now:g}")
        return now, now - before

    def watch(at: float) -> list[float]:
        used = []
        for _ in range(slices):
            sleep(window / slices)
            at, more = grown(at)
            used.append(more)
        return used

    start = clock()
    idle = watch(read())
    idle_rate = sum(idle) / (clock() - start)
    before, start = read(), clock()
    result = run()
    returned = clock()
    at, during = grown(before)
    after = watch(at)
    ended = clock()
    most = max(idle) + tolerance
    busy = [n for n, used in enumerate(after, 1) if used > most]
    settled = not busy or busy[-1] <= slices - quiet
    reason = "" if settled else f"slice {busy[-1]} of {slices} was still busy: use a longer window"
    return SettledCost(
        result=result,
        during=during - idle_rate * (returned - start),
        later=sum(after) - idle_rate * (ended - returned),
        settled=settled,
        slices=tuple(after),
        idle_slices=tuple(idle),
        reason=reason,
    )
