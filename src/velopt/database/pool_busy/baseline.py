"""The usual way: a time limit, and one error for everything that can go wrong."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from typing import TypeVar

C = TypeVar("C")


@asynccontextmanager
async def acquire(
    checkout: Callable[[], AbstractAsyncContextManager[C]], *, wait: float
) -> AsyncIterator[C]:
    """``TimeoutError`` after ``wait`` seconds, whether the pool is full or the server is gone."""
    async with AsyncExitStack() as block:
        async with asyncio.timeout(wait):
            connection = await block.enter_async_context(checkout())
        yield connection
