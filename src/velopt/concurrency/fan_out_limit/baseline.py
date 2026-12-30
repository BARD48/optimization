"""The usual ways: ``asyncio.gather``, alone or with a semaphore around each call."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


async def gather_all(work: Callable[[T], Awaitable[R]], items: Iterable[T]) -> list[R]:
    """Start every call at once. After a failure the other calls run on in the background."""
    return list(await asyncio.gather(*(work(item) for item in items)))


async def gather_with_semaphore(
    work: Callable[[T], Awaitable[R]], items: Iterable[T], *, limit: int
) -> list[R]:
    """Limits the calls, but still makes a task for every item before the first one ends."""
    places = asyncio.Semaphore(limit)

    async def one(item: T) -> R:
        async with places:
            return await work(item)

    return list(await asyncio.gather(*(one(item) for item in items)))
