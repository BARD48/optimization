"""The usual way: just ask. Without an index the database looks at every row."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any


def rare_rows(
    connection: sqlite3.Connection, table: str, columns: Sequence[str], condition: str
) -> list[Any]:
    """The rows that meet ``condition``, sorted by ``columns``.

    The same query serves the optimized way: the index changes how it is answered, not its text.
    """
    names = ", ".join(f'"{column}"' for column in columns)
    return connection.execute(
        f'SELECT {names} FROM "{table}" WHERE {condition} ORDER BY {names}'
    ).fetchall()
