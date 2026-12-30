"""The usual way: an ordinary index on the flag."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any


class IndexedFlag:
    """The same questions. The index has an entry for every row, most of them with one value."""

    def __init__(
        self, connection: sqlite3.Connection, table: str, key: str, column: str, *, usual: int = 1
    ) -> None:
        self._connection = connection
        self._table, self._key, self._flag = table, key, column
        self._usual = int(usual)

    def install(self) -> None:
        self._connection.execute(
            f'CREATE INDEX IF NOT EXISTS "{self._table}_{self._flag}" '
            f'ON "{self._table}" ("{self._flag}", "{self._key}")'
        )

    def _select(self, columns: Sequence[str], condition: str) -> list[Any]:
        shown = ", ".join(f'"{name}"' for name in columns)
        return self._connection.execute(
            f'SELECT {shown} FROM "{self._table}" WHERE {condition} ORDER BY "{self._key}"'
        ).fetchall()

    def rare(self, columns: Sequence[str]) -> list[Any]:
        return self._select(
            columns, f'"{self._flag}" = {1 - self._usual} OR "{self._flag}" IS NULL'
        )

    def usual(self, columns: Sequence[str]) -> list[Any]:
        return self._select(columns, f'"{self._flag}" = {self._usual}')
