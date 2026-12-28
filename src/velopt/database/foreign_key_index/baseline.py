"""The usual way: declare the foreign key, and delete parents without a second thought."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any


def delete_parents(
    connection: sqlite3.Connection, table: str, key: str, values: Iterable[Any]
) -> int:
    """Delete rows by key and return how many there were.

    The optimized way runs the same statement. With enforced foreign keys the database looks for
    children of every deleted row, and without an index on them it reads the whole child table.
    """
    cursor = connection.executemany(
        f'DELETE FROM "{table}" WHERE "{key}" = ?', ((value,) for value in values)
    )
    return cursor.rowcount
