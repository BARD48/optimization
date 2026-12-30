"""The usual way: insert into the table as it is, with every index in place."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any


def load(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    replace: bool = False,
) -> int:
    """One transaction and one prepared statement, but each row goes into each index at once."""
    names = ", ".join(f'"{column}"' for column in columns)
    marks = ", ".join("?" * len(columns))
    with connection:
        if replace:
            connection.execute(f'DELETE FROM "{table}"')
        loaded = connection.executemany(
            f'INSERT INTO "{table}" ({names}) VALUES ({marks})', rows
        ).rowcount
        connection.execute(f'ANALYZE "{table}"')
    return max(loaded, 0)
