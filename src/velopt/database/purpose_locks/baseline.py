"""The usual way: lock the parent's row, whatever the work is about."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg import sql


@contextmanager
def parent_lock(connection: psycopg.Connection[Any], table: str, key: int) -> Iterator[None]:
    """Everything that touches this parent waits: other work, updates, and new children."""
    query = sql.SQL("SELECT 1 FROM {} WHERE id = %s FOR UPDATE").format(sql.Identifier(table))
    with connection.transaction():
        connection.execute(query, (key,))
        yield
