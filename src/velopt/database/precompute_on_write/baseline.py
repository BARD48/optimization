"""The usual way: ask in every query whether a newer version exists."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any


class VersionQuery:
    """The same questions, answered by joining the table with itself."""

    def __init__(
        self, connection: sqlite3.Connection, table: str, *, key: str, series: str, version: str
    ) -> None:
        self._connection = connection
        self._table, self._key = table, key
        self._series, self._version = series, version
        self._later = (
            f'FROM "{table}" AS n WHERE n."{series}" = t."{series}" '
            f'AND (n."{version}", n."{key}") > (t."{version}", t."{key}")'
        )

    def install(self) -> None:
        """An index that makes each look for a newer version as short as it can be."""
        self._connection.execute(
            f'CREATE INDEX IF NOT EXISTS "{self._table}_order" '
            f'ON "{self._table}" ("{self._series}", "{self._version}", "{self._key}")'
        )

    def newer(self, key: Any) -> Any:
        row = self._connection.execute(
            f'SELECT (SELECT n."{self._key}" {self._later} '
            f'ORDER BY n."{self._version}", n."{self._key}" LIMIT 1) '
            f'FROM "{self._table}" AS t WHERE t."{self._key}" = ?',
            (key,),
        ).fetchone()
        return row[0] if row else None

    def current(self, columns: Sequence[str]) -> list[Any]:
        shown = ", ".join(f't."{name}"' for name in columns)
        return self._connection.execute(
            f'SELECT {shown} FROM "{self._table}" AS t '
            f'WHERE NOT EXISTS (SELECT 1 {self._later}) ORDER BY t."{self._key}"'
        ).fetchall()
