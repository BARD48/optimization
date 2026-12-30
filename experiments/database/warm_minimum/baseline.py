"""A pool that opens a connection when one is needed and none is idle."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class OnDemandPool(Generic[C]):
    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        close: Callable[[C], Awaitable[object]],
        size: int,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        self._connect, self._close = connect, close
        self._idle: list[C] = []
        self._places = asyncio.Semaphore(size)

    async def start(self) -> None:
        """One connection, so that a wrong address or password is found at the start."""
        self._idle.append(await self._connect())

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[C]:
        async with self._places:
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
