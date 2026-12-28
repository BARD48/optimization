"""An async queue with a limit on items and on bytes."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class ByteQueue(Generic[T]):
    """Holds at most ``max_items`` items that together have at most ``max_bytes``.

    An item that is larger than ``max_bytes`` on its own waits until the queue is empty and then
    passes alone, so it is slow but never stuck. Items leave in the order in which :meth:`put` was
    called: a small item does not overtake a large one that waits for room. For one event loop; it
    is not thread-safe.
    """

    def __init__(
        self, *, max_items: int, max_bytes: int, size: Callable[[T], int] | None = None
    ) -> None:
        """``size(item)`` says how many bytes an item counts; without it ``len(item)``."""
        if max_items < 1 or max_bytes < 1:
            raise ValueError("max_items and max_bytes must be at least 1")
        self._max_items, self._max_bytes = max_items, max_bytes
        self._size: Callable[[Any], int] = size or len
        self._items: deque[tuple[T, int]] = deque()
        self._getters: deque[asyncio.Future[None]] = deque()
        self._putters: deque[tuple[asyncio.Future[None], int]] = deque()
        # With what has been promised to putters that were let in and have not run yet.
        self._count = self._bytes = 0
        self._arriving = 0

    def __len__(self) -> int:
        """How many items are in the queue."""
        return len(self._items)

    @property
    def held_bytes(self) -> int:
        """The bytes of the items in the queue."""
        return sum(size for _, size in self._items) if self._arriving else self._bytes

    def _fits(self, size: int) -> bool:
        if self._count == 0:
            return True
        return self._count < self._max_items and self._bytes + size <= self._max_bytes

    async def put(self, item: T) -> None:
        """Wait for room, then add ``item``. If this is cancelled, the item is not in the queue."""
        size = self._size(item)
        if size < 0:
            raise ValueError("an item cannot have a negative size")
        if self._putters or self._arriving or not self._fits(size):
            turn = asyncio.get_running_loop().create_future()
            self._putters.append((turn, size))
            try:
                await turn
            except asyncio.CancelledError:
                if turn.done() and not turn.cancelled():
                    self._arriving -= 1  # room was made at the same moment: give it back
                    self._count -= 1
                    self._bytes -= size
                else:
                    with suppress(ValueError):
                        self._putters.remove((turn, size))
                self._let_in()
                raise
            self._arriving -= 1
        else:
            self._count += 1
            self._bytes += size
        self._items.append((item, size))
        self._wake_a_getter()
        self._let_in()

    async def get(self) -> T:
        """Wait for an item and take the oldest. If this is cancelled, no item is lost."""
        while not self._items:
            turn = asyncio.get_running_loop().create_future()
            self._getters.append(turn)
            try:
                await turn
            except asyncio.CancelledError:
                with suppress(ValueError):
                    self._getters.remove(turn)
                if self._items and turn.done() and not turn.cancelled():
                    self._wake_a_getter()  # it was our turn; somebody else must take it
                raise
        item, size = self._items.popleft()
        self._count -= 1
        self._bytes -= size
        self._let_in()
        return item

    def _wake_a_getter(self) -> None:
        while self._getters:
            turn = self._getters.popleft()
            if not turn.done():
                turn.set_result(None)
                return

    def _let_in(self) -> None:
        """Promise room to waiting putters, strictly in order."""
        while self._putters:
            turn, size = self._putters[0]
            if not turn.done():
                if not self._fits(size):
                    return
                self._count += 1
                self._bytes += size
                self._arriving += 1
                turn.set_result(None)
            self._putters.popleft()
