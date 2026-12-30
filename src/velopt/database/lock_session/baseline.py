"""The usual way: every job takes a connection from the pool and locks on it."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

import psycopg


class PooledLocks:
    """An advisory lock belongs to a session, so each held lock keeps one connection busy."""

    def __init__(
        self, checkout: Callable[[], AbstractAsyncContextManager[psycopg.AsyncConnection[Any]]]
    ) -> None:
        self._checkout = checkout

    @asynccontextmanager
    async def hold(self, key: int) -> AsyncIterator[None]:
        async with self._checkout() as connection:
            await connection.execute("SELECT pg_advisory_lock(%s::bigint)", (key,))
            try:
                yield
            finally:
                await connection.execute("SELECT pg_advisory_unlock(%s::bigint)", (key,))
