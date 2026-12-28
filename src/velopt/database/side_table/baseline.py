"""The usual way: the busy column stands in the wide row and is updated there."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any


class ColumnValues:
    """The same operations on a column of the table itself, which is also the view."""

    def __init__(self, connection: sqlite3.Connection, table: str, key: str, column: str) -> None:
        self._connection = connection
        self.view = table
        self._set = f'UPDATE "{table}" SET "{column}" = ? WHERE "{key}" = ?'
        self._get = f'SELECT "{column}" FROM "{table}" WHERE "{key}" = ?'

    def set_many(self, values: Iterable[tuple[Any, Any]]) -> int:
        """Every value rewrites the row it stands in, all columns included."""
        outside = not self._connection.in_transaction
        stored = self._connection.executemany(
            self._set, ((value, key) for key, value in values)
        ).rowcount
        if outside:
            self._connection.commit()
        return max(stored, 0)

    def get(self, key: Any) -> Any:
        row = self._connection.execute(self._get, (key,)).fetchone()
        return None if row is None else row[0]
