"""The usual way in a loop: one statement and one commit for every row."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any


def insert_many(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
) -> int:
    """Each row is safe on its own. If one fails, the rows before it stay in the table."""
    names = ", ".join(f'"{column}"' for column in columns)
    sql = f'INSERT INTO "{table}" ({names}) VALUES ({", ".join("?" * len(columns))})'
    count = 0
    for row in rows:
        connection.execute(sql, row)
        connection.commit()
        count += 1
    return count
