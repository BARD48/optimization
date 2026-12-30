"""Let other tasks run during a long loop: every few milliseconds, whatever an item costs.

A loop over many small steps has no ``await`` in it, so the event loop gets no turn until it ends.
Giving way after every item, or after every hundred, is either far too often or far too seldom,
because nobody knows what an item costs. A budget of time is right for all of them.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Iterable
from typing import TypeVar

T = TypeVar("T")


def sliced(
    items: Iterable[T],
    *,
    budget: float = 0.005,
    clock: Callable[[], float] = time.perf_counter,
) -> AsyncIterator[T]:
    """The same items for an ``async for``, with a pause for other tasks when it is due.

    Before each item the time since the last pause is compared with ``budget`` seconds; if it is
    used up, the event loop gets one turn. So one stretch lasts at most ``budget`` plus the work
    on one item. Time in which the body waits for something counts as well; it can only make a
    pause come early.

    Everything runs in the calling task: no lock is needed, but other tasks may change shared data
    during a pause. Cancelling the task takes effect at the next pause.
    """
    if budget < 0:
        raise ValueError("budget must not be negative")
    return _slices(items, budget, clock)


async def _slices(
    items: Iterable[T], budget: float, clock: Callable[[], float]
) -> AsyncIterator[T]:
    due = clock() + budget
    for item in items:
        if clock() >= due:
            await asyncio.sleep(0)
            due = clock() + budget
        yield item
