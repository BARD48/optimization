"""An async connection pool that closes what a short period did not need.

A burst opens many connections. The usual time limit on idle ones often never fires, because a
periodic job or a health check takes the oldest connection each time and so keeps all of them
fresh in turn. This pool asks another question: how many connections lay idle during the *whole*
last period? That many were not needed, however busy the others were, and are closed.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class ShrinkingPool(Generic[C]):
    """Between ``minimum`` and ``maximum`` connections, opened on demand, for one event loop.

    ``minimum`` is what this kind of process should keep ready: a few for one that answers
    users, zero for one that works now and then. The pool opens none before they are needed.
    Every ``period`` seconds, as long as there is something to close, it closes as many
    connections as were idle all through the period, but keeps ``minimum``. One in use is never
    closed. ``peak`` tells how many were in use at once so far: set ``maximum`` a little above.

    ``is_broken`` says without a statement whether a connection failed while it was used; such a
    one is closed when it comes back. Callers are served in the order they came, and a cancelled
    one gives back what it had. ``sleep`` is there for tests.
    """

    def __init__(
        self,
        connect: Callable[[], Awaitable[C]],
        is_broken: Callable[[C], bool],
        close: Callable[[C], Awaitable[object]],
        *,
        minimum: int,
        maximum: int,
        period: float = 30.0,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if not 0 <= minimum <= maximum or maximum < 1:
            raise ValueError("0 <= minimum <= maximum and 1 <= maximum must hold")
        if period <= 0:
            raise ValueError("period must be positive")
        self._connect, self._is_broken, self._close = connect, is_broken, close
        self._minimum, self._maximum = minimum, maximum
        self._period, self._sleep = period, sleep
        self._slots = asyncio.Semaphore(maximum)
        # The end is used first, so the ones nobody needs gather at the start.
        self._idle: list[C] = []
        self._in_use = 0
        self._peak = 0
        self._never_needed = 0  # the fewest idle ones at any moment of this period
        self._keeper: asyncio.Task[None] | None = None
        self._closing: set[asyncio.Task[object]] = set()
        self._closed = False

    @property
    def size(self) -> int:
        """Connections open now, in use or idle."""
        return self._in_use + len(self._idle)

    @property
    def peak(self) -> int:
        """The most connections that were in use at the same time."""
        return self._peak

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[C]:
        """Borrow a connection; opens one when none is idle."""
        async with self._slots:
            if self._closed:
                raise RuntimeError("the pool is closed")
            self._in_use += 1
            self._peak = max(self._peak, self._in_use)
            try:
                if self._idle:
                    connection = self._idle.pop()
                    self._never_needed = min(self._never_needed, len(self._idle))
                else:
                    self._never_needed = 0
                    connection = await self._connect()
                try:
                    yield connection
                finally:
                    if self._is_broken(connection):
                        self._retire([connection])
                    else:
                        self._idle.append(connection)
            finally:
                self._in_use -= 1
                if self.size > self._minimum and self._keeper is None and not self._closed:
                    self._keeper = asyncio.create_task(self._shrink())

    async def close(self) -> None:
        """Refuse new callers, wait until every connection is back, and close them all."""
        self._closed = True
        if self._keeper is not None:
            self._keeper.cancel()
            await asyncio.wait([self._keeper])
        taken = 0
        try:
            while taken < self._maximum:
                await self._slots.acquire()
                taken += 1
            self._close_first(len(self._idle))
            while self._closing:
                await asyncio.wait(self._closing)
        finally:
            for _ in range(taken):  # a second call must not wait for ever
                self._slots.release()

    async def _shrink(self) -> None:
        """Runs only while there is more than the minimum, so an idle pool has no timer."""
        try:
            while self.size > self._minimum:
                self._never_needed = len(self._idle)
                await self._sleep(self._period)
                self._close_first(min(self._never_needed, self.size - self._minimum))
        finally:
            self._keeper = None

    def _close_first(self, count: int) -> None:
        leaving, self._idle = self._idle[:count], self._idle[count:]
        self._retire(leaving)

    def _retire(self, connections: list[C]) -> None:
        """Close them in tasks of their own, which no caller waits for and no cancel cuts off."""
        for connection in connections:
            task = asyncio.ensure_future(self._close(connection))
            self._closing.add(task)
            task.add_done_callback(self._forget)

    def _forget(self, task: asyncio.Task[object]) -> None:
        self._closing.discard(task)
        if not task.cancelled():
            task.exception()  # an error while closing changes nothing: it is gone either way
