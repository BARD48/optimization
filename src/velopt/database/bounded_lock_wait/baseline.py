"""The usual way: run the statements and wait for the lock as long as it takes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, LiteralString

import psycopg


def alter(connection: psycopg.Connection[Any], statements: Iterable[LiteralString]) -> None:
    """While this waits for one long query, every new query on the table waits behind it."""
    with connection.transaction():
        for statement in statements:
            connection.execute(statement)
