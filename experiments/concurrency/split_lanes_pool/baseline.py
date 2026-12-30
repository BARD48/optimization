"""The usual way: one pool for everybody."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class SharedPool:
    """Whoever comes first gets the next free place, whatever it is for."""

    def __init__(self, places: int) -> None:
        self._places = asyncio.Semaphore(places)

    @asynccontextmanager
    async def place(self, lane: str) -> AsyncIterator[None]:
        async with self._places:
            yield
