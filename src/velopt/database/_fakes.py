"""An in-memory server and pool, so that pool techniques can be shown without a database.

Connections cost a little time to open and to use, can be cut by a restart of the server, and
everything is counted.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class ConnectionLost(ConnectionError):
    """The server went away; this connection will never work again."""


class FakeConnection:
    def __init__(self, server: FakeServer, number: int) -> None:
        self.server, self.number = server, number
        self.alive = True
        self.closed = False
        #: Known on this side only after a statement failed, as with a real driver.
        self.broken = False

    async def execute(self, value: int = 0) -> int:
        """One statement: its answer is ``value + 1``."""
        self.server.statements += 1
        self.server.busy += 1
        try:
            await asyncio.sleep(self.server.statement_seconds)
        finally:
            self.server.busy -= 1
        if self.closed or not self.alive:
            self.broken = True
            raise ConnectionLost(f"connection {self.number} is gone")
        return value + 1

    async def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.server.open.discard(self)
        await asyncio.sleep(0)


class FakeServer:
    """Opens connections and counts them. ``open`` holds those nobody closed yet."""

    def __init__(self, *, connect_seconds: float = 0.0, statement_seconds: float = 0.0) -> None:
        self.connect_seconds = connect_seconds
        self.statement_seconds = statement_seconds
        self.open: set[FakeConnection] = set()
        self.opened = 0
        self.statements = 0
        #: Statements running at this moment.
        self.busy = 0
        self.peak = 0
        self.up = True

    async def connect(self) -> FakeConnection:
        await asyncio.sleep(self.connect_seconds)
        if not self.up:
            raise ConnectionLost("the server refuses connections")
        self.opened += 1
        connection = FakeConnection(self, self.opened)
        self.open.add(connection)
        self.peak = max(self.peak, len(self.open))
        return connection

    def restart(self) -> None:
        """Cut every connection that is open now. New ones work."""
        for connection in self.open:
            connection.alive = False


class FakePool:
    """The usual pool: ``size`` connections, first come first served, no checks."""

    def __init__(self, server: FakeServer, size: int) -> None:
        self.server, self.size = server, size
        self.idle: list[FakeConnection] = []
        self.in_use = 0
        self.peak = 0
        self.checkouts = 0
        self._slots = asyncio.Semaphore(size)

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[FakeConnection]:
        async with self._slots:
            connection = self.idle.pop() if self.idle else await self.server.connect()
            self.in_use += 1
            self.checkouts += 1
            self.peak = max(self.peak, self.in_use)
            try:
                yield connection
            finally:
                self.in_use -= 1
                if connection.broken:
                    self.server.open.discard(connection)
                else:
                    self.idle.append(connection)

    async def close(self) -> None:
        while self.idle:
            await self.idle.pop().close()


class SharedServer:
    """A server with a few processors that all running statements share in small slices.

    More statements than processors do not add work that gets done; each of them is served more
    rarely. Every slice then also costs a switch, because another statement ran in between.
    """

    def __init__(
        self, processors: int, *, slice_seconds: float = 0.001, switch_seconds: float = 0.0
    ) -> None:
        self.processors = processors
        self.slice_seconds, self.switch_seconds = slice_seconds, switch_seconds
        self.active = 0
        self.peak = 0
        #: Seconds of processor time, switches included.
        self.worked = 0.0
        self._free = asyncio.Semaphore(processors)

    async def run(self, seconds: float) -> None:
        """One statement that needs ``seconds`` of a processor."""
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            while seconds > 1e-9:
                part = min(seconds, self.slice_seconds)
                async with self._free:
                    cost = part + (self.switch_seconds if self.active > self.processors else 0.0)
                    self.worked += cost
                    await asyncio.sleep(cost)
                seconds -= part
        finally:
            self.active -= 1
