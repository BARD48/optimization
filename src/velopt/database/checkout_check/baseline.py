"""The usual way: hand out whatever lies in the pool, and let the caller find out."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class TrustingPool(Generic[C]):
    """Up to ``size`` connections. A dead one reaches the caller, whose statement fails."""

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
