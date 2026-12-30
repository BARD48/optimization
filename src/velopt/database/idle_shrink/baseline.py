"""The usual way: the pool grows with the first burst and keeps what it has."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class KeepingPool(Generic[C]):
    """Up to ``maximum`` connections; one that was opened stays open until the pool is closed."""

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        is_broken: Callable[[C], bool],
        close: Callable[[C], Awaitable[object]],
        *,
        maximum: int,
    ) -> None:
        self._connect, self._is_broken, self._close = connect, is_broken, close
        self._slots = asyncio.Semaphore(maximum)
        self._idle: list[C] = []

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[C]:
        async with self._slots:
            connection = self._idle.pop(0) if self._idle else await self._connect()
            try:
                yield connection
            finally:
                if self._is_broken(connection):
                    await self._close(connection)
                else:
                    self._idle.append(connection)

    async def close(self) -> None:
        while self._idle:
            await self._close(self._idle.pop())
