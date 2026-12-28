"""The usual way: one semaphore for all outgoing calls."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Hashable
from contextlib import asynccontextmanager


class OnePool:
    """Bounds the total. Whoever hangs keeps the slots."""

    def __init__(self, total: int) -> None:
        self._slots = asyncio.Semaphore(total)

    @asynccontextmanager
    async def slot(
        self, dependency: Hashable, *, ready: Callable[[], Awaitable[object]] | None = None
    ) -> AsyncIterator[None]:
        async with self._slots:
            if ready is not None:
                await ready()
            yield
