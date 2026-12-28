"""The usual way: fetch everything, then work through it."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Mapping, Sequence
from typing import Any


def iter_batches(
    connection: sqlite3.Connection,
    sql: str,
    parameters: Sequence[Any] | Mapping[str, Any] = (),
    *,
    size: int = 1000,
) -> Generator[list[Any], None, None]:
    """The same lists of rows, cut from a complete result that stays in memory until the end."""
    rows = connection.execute(sql, parameters).fetchall()
    for start in range(0, len(rows), size):
        yield rows[start : start + size]
