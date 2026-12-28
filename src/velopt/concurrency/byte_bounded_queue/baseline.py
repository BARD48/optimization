"""The usual way: a queue that counts items."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class CountQueue(Generic[T]):
    """``asyncio.Queue`` with ``maxsize``. It adds up the bytes but does not act on them."""

    def __init__(self, *, max_items: int, size: Callable[[T], int] | None = None) -> None:
        self._size: Callable[[Any], int] = size or len
        self._queue: asyncio.Queue[T] = asyncio.Queue(max_items)
        self.held_bytes = 0

    def __len__(self) -> int:
        return self._queue.qsize()

    async def put(self, item: T) -> None:
        await self._queue.put(item)
        self.held_bytes += self._size(item)

    async def get(self) -> T:
        item = await self._queue.get()
        self.held_bytes -= self._size(item)
        return item
