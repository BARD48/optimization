"""The usual way: a constant number of background slots, whatever else is going on."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager


class FixedBackground:
    """Few slots waste the quiet hours, many slots harm the busy ones."""

    def __init__(self, slots: int) -> None:
        self._slots = asyncio.Semaphore(slots)

    @contextmanager
    def foreground(self) -> Iterator[None]:
        yield

    @asynccontextmanager
    async def background(self) -> AsyncIterator[None]:
        async with self._slots:
            yield
