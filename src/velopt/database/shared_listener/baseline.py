"""The usual way: every subscriber opens a connection of its own and listens on it."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing, asynccontextmanager
from typing import Any

import psycopg
from psycopg import sql

from velopt.database.shared_listener.optimized import CHANNEL


class OwnListener:
    """A subscriber with a server process of its own. Every signal is a wake-up."""

    def __init__(self, connection: psycopg.AsyncConnection[Any], topic: str) -> None:
        self._connection, self._topic = connection, topic

    async def wait(self) -> str:
        while True:
            async with aclosing(self._connection.notifies(stop_after=1)) as signals:
                async for heard in signals:
                    if heard.payload == self._topic:
                        return "signal"


@asynccontextmanager
async def listen(
    connect: Callable[[], Awaitable[psycopg.AsyncConnection[Any]]], topic: str
) -> AsyncIterator[OwnListener]:
    connection = await connect()
    try:
        await connection.set_autocommit(True)
        await connection.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))
        yield OwnListener(connection, topic)
    finally:
        await connection.close()
