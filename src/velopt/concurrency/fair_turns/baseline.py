"""The usual way: first in, first out, whoever the sender is."""

from __future__ import annotations

from collections import deque
from collections.abc import Hashable
from typing import Generic, TypeVar

T = TypeVar("T")


class FifoQueue(Generic[T]):
    """A ``deque`` with the interface of the fair queue. Tenant and flow are ignored."""

    def __init__(self) -> None:
        self._items: deque[T] = deque()

    def __len__(self) -> int:
        return len(self._items)

    def push(self, item: T, tenant: Hashable, flow: Hashable = None) -> None:
        self._items.append(item)

    def pop(self) -> T:
        return self._items.popleft()
