"""The usual way: a connection that turned out to be dead is thrown away, and only that one."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class PlainPool(Generic[C]):
    """Up to ``size`` connections. After a restart each dead one is found by a caller of its own."""

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        is_broken: Callable[[C], bool],
        close: Callable[[C], Awaitable[object]],
        *,
        size: int,
    ) -> None:
        self._connect, self._is_broken, self._close = connect, is_broken, close
        self._slots = asyncio.Semaphore(size)
        self._idle: list[C] = []

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[C]:
        async with self._slots:
            connection = self._idle.pop() if self._idle else await self._connect()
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
