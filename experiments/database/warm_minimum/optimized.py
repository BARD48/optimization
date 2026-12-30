"""A pool that opens its connections before anybody asks for one.

Opening a connection takes a few round trips and a new process or thread in the server. Here
``minimum`` connections are opened at the start, all at the same time, and a connection that is
lost is replaced on the spot, so that this many are always there.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Generic, TypeVar

C = TypeVar("C")


class WarmPool(Generic[C]):
    """At most ``size`` connections, ``minimum`` of them always open after :meth:`start`."""

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        close: Callable[[C], Awaitable[object]],
        size: int,
        *,
        minimum: int | None = None,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        self.minimum = size if minimum is None else minimum
        if not 0 <= self.minimum <= size:
            raise ValueError("minimum must be between 0 and size")
        self.in_use = 0
        self._connect, self._close = connect, close
        self._idle: list[C] = []
        self._places = asyncio.Semaphore(size)

    @property
    def idle(self) -> int:
        return len(self._idle)

    async def start(self) -> None:
        """Open ``minimum`` connections. If one fails, close the others and raise its error.

        Call it once, before the first lease.
        """
        missing = self.minimum - self.in_use - self.idle
        opening = [asyncio.ensure_future(self._connect()) for _ in range(missing)]
        try:
            await asyncio.gather(*opening)
        except BaseException:
            for one in opening:
                one.cancel()
            results = await asyncio.gather(*opening, return_exceptions=True)
            opened = [one for one in results if not isinstance(one, BaseException)]
            await asyncio.gather(*map(self._close, opened))
            raise
        self._idle.extend(one.result() for one in opening)

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[C]:
        """A connection for the block. An error in the block closes it, its state is unknown."""
        async with self._places:
            connection = self._idle.pop() if self._idle else await self._connect()
            self.in_use += 1
            fine = False
            try:
                yield connection
                fine = True
            finally:
                self.in_use -= 1
                if fine:
                    self._idle.append(connection)
                else:
                    await self._close(connection)
                    if self.in_use + self.idle < self.minimum:
                        with suppress(Exception):  # the next lease tries again and reports it
                            self._idle.append(await self._connect())

    async def aclose(self) -> None:
        """Close the idle connections."""
        while self._idle:
            await self._close(self._idle.pop())
