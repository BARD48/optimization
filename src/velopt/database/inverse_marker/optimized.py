"""A marker for the minority of a flag.

``active`` is 1 for nearly every row. An index on it holds an entry for each of them, although
queries look for the few others. Here the few others get a marker, the many have NULL, and a
partial index holds the marked rows only. Triggers set the marker, so that no writer can forget it.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


@contextmanager
def _all_or_nothing(connection: sqlite3.Connection) -> Iterator[None]:
    """A transaction of its own, or a savepoint when the caller has one open."""
    nested = connection.in_transaction
    try:
        connection.execute("SAVEPOINT minority_flag" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE minority_flag" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO minority_flag" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE minority_flag")
        raise


class MinorityFlag:
    """The rows of ``table`` whose flag ``column`` is not ``usual`` (0 or 1), found by a marker.

    The flag stays the truth and is written as before. The marker is a further column,
    ``<column>_rare``: 1 where the flag has any other value, NULL included, and NULL where it is
    ``usual``. ``key`` is the unique key of the table and the order of the results.
    """

    def __init__(
        self, connection: sqlite3.Connection, table: str, key: str, column: str, *, usual: int = 1
    ) -> None:
        if usual not in (0, 1):
            raise ValueError("usual must be 0 or 1")
        self._connection = connection
        self._names = (table, f"{column}_rare")
        self._table, self._key, self._flag = map(_quoted, (table, key, column))
        self._marker = _quoted(f"{column}_rare")
        self._usual = int(usual)

    def _wanted(self, row: str) -> str:
        """The marker a row should have, as an SQL expression."""
        return f"CASE WHEN {row}.{self._flag} IS {self._usual} THEN NULL ELSE 1 END"

    def install(self) -> None:
        """Add the marker, fill it, and create the triggers and the index, all or nothing.

        A second call changes nothing. Existing writers need no change: the triggers follow
        inserts, updates of the flag, and also correct a marker somebody wrote by hand.
        """
        table, marker = self._names
        known = {
            name
            for (name,) in self._connection.execute(
                "SELECT name FROM pragma_table_info(?)", (table,)
            )
        }
        put_right = (
            f"WHEN NEW.{self._marker} IS NOT ({self._wanted('NEW')}) "
            f"BEGIN UPDATE {self._table} SET {self._marker} = {self._wanted('NEW')} "
            f"WHERE {self._key} = NEW.{self._key}; END"
        )
        with _all_or_nothing(self._connection):
            if marker not in known:
                self._connection.execute(
                    f"ALTER TABLE {self._table} ADD COLUMN {self._marker} INTEGER"
                )
            self._connection.execute(
                f"UPDATE {self._table} SET {self._marker} = {self._wanted(self._table)} "
                f"WHERE {self._marker} IS NOT ({self._wanted(self._table)})"
            )
            self._connection.execute(
                f"CREATE TRIGGER IF NOT EXISTS {_quoted(f'{table}_{marker}_new')} "
                f"AFTER INSERT ON {self._table} {put_right}"
            )
            self._connection.execute(
                f"CREATE TRIGGER IF NOT EXISTS {_quoted(f'{table}_{marker}_set')} "
                f"AFTER UPDATE OF {self._flag}, {self._marker} ON {self._table} {put_right}"
            )
            self._connection.execute(
                f"CREATE INDEX IF NOT EXISTS {_quoted(f'{table}_{marker}_rows')} "
                f"ON {self._table} ({self._key}) WHERE {self._marker} = 1"
            )

    def _select(self, columns: Sequence[str], condition: str) -> list[Any]:
        shown = ", ".join(f"{self._table}.{_quoted(name)}" for name in columns)
        return self._connection.execute(
            f"SELECT {shown} FROM {self._table} WHERE {self._table}.{self._marker} {condition} "
            f"ORDER BY {self._table}.{self._key}"
        ).fetchall()

    def rare(self, columns: Sequence[str]) -> list[Any]:
        """``columns`` of the marked rows, through the small index."""
        return self._select(columns, "= 1")

    def usual(self, columns: Sequence[str]) -> list[Any]:
        """``columns`` of all other rows. They are most of the table, so it is read as a whole."""
        return self._select(columns, "IS NULL")

    def mismatches(self) -> int:
        """Rows whose marker does not fit the flag; 0 unless triggers were off or removed."""
        row = self._connection.execute(
            f"SELECT count(*) FROM {self._table} "
            f"WHERE {self._marker} IS NOT ({self._wanted(self._table)})"
        ).fetchone()
        return int(row[0])
