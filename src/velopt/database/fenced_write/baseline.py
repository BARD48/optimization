"""The usual way: the job took a lock when it started, so it writes."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import psycopg


@asynccontextmanager
async def assumed(
    connection: psycopg.AsyncConnection[Any], key: int, session_pid: int
) -> AsyncIterator[psycopg.AsyncConnection[Any]]:
    """A plain transaction. Nobody asks whether ``session_pid`` still holds the lock ``key``."""
    async with connection.transaction():
        yield connection
