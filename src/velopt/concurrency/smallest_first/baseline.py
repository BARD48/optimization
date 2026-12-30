"""The usual ways: first in, first out, and strictly by size."""

from __future__ import annotations

from collections import deque
from heapq import heappop, heappush
from typing import Generic, TypeVar

T = TypeVar("T")


class FifoQueue(Generic[T]):
    """In the order of arrival. One big job delays every small one behind it."""

    def __init__(self) -> None:
        self._items: deque[T] = deque()

    def __len__(self) -> int:
        return len(self._items)

    def push(self, item: T, size: float) -> None:
        self._items.append(item)

    def pop(self) -> T:
        return self._items.popleft()


class SmallestFirstQueue(Generic[T]):
    """Strictly by size. A big job waits as long as smaller ones keep coming."""

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, T]] = []
        self._arrived = 0

    def __len__(self) -> int:
        return len(self._heap)

    def push(self, item: T, size: float) -> None:
        heappush(self._heap, (size, self._arrived, item))
        self._arrived += 1

    def pop(self) -> T:
        return heappop(self._heap)[2]
