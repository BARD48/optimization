"""Small jobs first, but nobody waits for ever.

Doing the shortest job first gives the lowest average wait there is. Done strictly, a big job never
starts while small ones keep coming. So every job has some patience: once it has waited that long,
it goes before all smaller ones.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from heapq import heapify, heappop, heappush
from typing import Generic, TypeVar

T = TypeVar("T")


class AgingQueue(Generic[T]):
    """Items by size, except that one which has waited longer than its patience goes first.

    Items of the same size come out in the order they went in. Among those whose patience has run
    out, the one that ran out first is next. ``patience`` is in seconds of ``clock``.

    ``push`` and ``pop`` are O(log n) on average. Not thread-safe: use it from one event loop, or
    under a lock.
    """

    def __init__(self, patience: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._patience = _positive("patience", patience)
        self._clock = clock
        self._items: dict[int, T] = {}  # number of arrival -> item, for everything that waits
        # Both hold (key, number). An item taken from one stays in the other until it surfaces.
        self._by_size: list[tuple[float, int]] = []
        self._by_due: list[tuple[float, int]] = []
        self._arrived = 0

    def __len__(self) -> int:
        return len(self._items)

    def push(self, item: T, size: float, patience: float | None = None) -> None:
        """Add ``item``. ``size`` is any number that grows with the work: bytes, rows, seconds.
        ``patience`` replaces the queue's own for this item."""
        size = _positive("size", size)
        wait = self._patience if patience is None else _positive("patience", patience)
        number = self._arrived
        self._arrived += 1
        self._items[number] = item
        heappush(self._by_size, (size, number))
        heappush(self._by_due, (self._clock() + wait, number))

    def pop(self) -> T:
        """Remove and return the next item. Raises ``IndexError`` if there is none."""
        if not self._items:
            raise IndexError("pop from an empty queue")
        self._drop_taken(self._by_due)
        late = self._by_due[0][0] <= self._clock()
        source = self._by_due if late else self._by_size
        self._drop_taken(source)
        _, number = heappop(source)
        item = self._items.pop(number)
        self._tidy()
        return item

    def _drop_taken(self, heap: list[tuple[float, int]]) -> None:
        while heap[0][1] not in self._items:
            heappop(heap)

    def _tidy(self) -> None:
        """Rebuild a heap that is mostly entries of items long gone. O(1) for each item overall."""
        for heap in (self._by_size, self._by_due):
            if len(heap) > 2 * len(self._items) + 16:
                heap[:] = [entry for entry in heap if entry[1] in self._items]
                heapify(heap)


def _positive(name: str, value: float) -> float:
    if not value >= 0:  # also refuses "not a number", which would break the heap's order
        raise ValueError(f"{name} must be a number from 0 up, not {value!r}")
    return value
