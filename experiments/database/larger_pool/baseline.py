"""A pool of a fixed size: whoever finds it empty waits."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class FixedPool(Generic[C]):
    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        close: Callable[[C], Awaitable[object]],
        size: int,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        self.size = size
        self.waited = 0.0
        self._connect, self._close, self._clock = connect, close, clock
        self._idle: list[C] = []
        self._places = asyncio.Semaphore(size)

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[C]:
        started = self._clock()
        async with self._places:
            self.waited += self._clock() - started
            connection = self._idle.pop() if self._idle else await self._connect()
            try:
                yield connection
            except BaseException:
                await self._close(connection)
                raise
            self._idle.append(connection)

    async def aclose(self) -> None:
        while self._idle:
            await self._close(self._idle.pop())
