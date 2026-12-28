"""The usual way: the order that was asked for, and a limit."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def plain_limit(
    connection: sqlite3.Connection,
    table: str,
    limit: int,
    *,
    order: Sequence[str] = (),
    columns: Sequence[str] = (),
    where: str = "1",
    parameters: Sequence[Any] | Mapping[str, Any] = (),
) -> list[tuple[Any, ...]]:
    """Right about the order, silent about rows that are equal in it."""
    terms = ", ".join(
        f'"{name.removeprefix("-")}"{" DESC" if name.startswith("-") else ""}' for name in order
    )
    wanted = ", ".join(f'"{name}"' for name in columns) or "*"
    sorting = f"ORDER BY {terms}" if order else ""
    sql = f'SELECT {wanted} FROM "{table}" WHERE {where} {sorting} LIMIT {limit:d}'
    return connection.execute(sql, parameters).fetchall()
