"""A pool that opens more connections while somebody waits, and closes them afterwards.

It has a normal size and an overflow. As long as the normal size is enough it behaves like a fixed
pool. When all connections are taken, up to ``overflow`` more are opened. They are closed as soon
as nobody waits any more.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class OverflowPool(Generic[C]):
    """``size`` connections that stay, and up to ``overflow`` more while callers wait.

    Without ``overflow`` the pool may double. ``waited`` adds up the seconds callers have waited
    for a place, ``peak`` is the largest number of connections in use.
    """

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        close: Callable[[C], Awaitable[object]],
        size: int,
        *,
        overflow: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        if overflow is None:
            overflow = size
        if overflow < 0:
            raise ValueError("overflow must not be negative")
        self.size = size
        self.in_use = 0
        self.peak = 0
        self.waited = 0.0
        self._connect, self._close, self._clock = connect, close, clock
        self._waiting = 0
        self._idle: list[C] = []
        self._places = asyncio.Semaphore(size + overflow)

    @property
    def idle(self) -> int:
        return len(self._idle)

    async def _place(self) -> None:
        started = self._clock()
        self._waiting += 1
        try:
            await self._places.acquire()
        finally:
            self._waiting -= 1
            self.waited += self._clock() - started

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[C]:
        """A connection for the block. An error in the block closes it, its state is unknown."""
        await self._place()
        try:
            connection = self._idle.pop() if self._idle else await self._connect()
            self.in_use += 1
            self.peak = max(self.peak, self.in_use)
            leaving: list[C] = []
            try:
                yield connection
            except BaseException:
                leaving.append(connection)
                raise
            else:
                self._idle.append(connection)
            finally:
                self.in_use -= 1
                while self._idle and not self._waiting and self.in_use + self.idle > self.size:
                    leaving.append(self._idle.pop())
                await asyncio.gather(*map(self._close, leaving))
        finally:
            self._places.release()

    async def aclose(self) -> None:
        """Close the idle connections. Leases that still run close theirs or leave them idle."""
        while self._idle:
            await self._close(self._idle.pop())
