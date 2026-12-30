"""The usual way: a bare task for each loop. An error ends it, and nobody hears about it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager


@asynccontextmanager
async def background(bodies: Iterable[Callable[[], Awaitable[object]]]) -> AsyncIterator[None]:
    tasks = [asyncio.ensure_future(body()) for body in bodies]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
