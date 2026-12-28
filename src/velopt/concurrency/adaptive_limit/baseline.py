"""The usual way: a limit chosen once."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from velopt.concurrency.adaptive_limit.optimized import Slot


class FixedLimit:
    """A semaphore. It hears the same signals and does nothing with them."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._places = asyncio.Semaphore(limit)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[Slot]:
        async with self._places:
            yield Slot()
