"""The usual way: ``CREATE INDEX IF NOT EXISTS`` when the program starts."""

from __future__ import annotations

from typing import Any, LiteralString

import psycopg
from psycopg import sql


def create_index(
    connection: psycopg.Connection[Any],
    table: str,
    name: str,
    definition: LiteralString,
    *,
    unique: bool = False,
) -> None:
    """Writes to the table wait until it is built. An index of that name is never looked at."""
    connection.execute(
        sql.SQL("CREATE {} INDEX IF NOT EXISTS {} ON {} {}").format(
            sql.SQL("UNIQUE" if unique else ""),
            sql.Identifier(name),
            sql.Identifier(*table.split(".")),
            sql.SQL(definition),
        )
    )
