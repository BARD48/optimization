"""A busy column in a table of its own.

"Last seen" changes with every visit; the profile it stands in does not. Stored together, each visit
rewrites the whole profile row. Stored beside it, a visit writes a few bytes, and a view shows the
two as one table again.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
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
        connection.execute("SAVEPOINT side_values" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE side_values" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO side_values" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE side_values")
        raise


class SideValues:
    """The values of one ``column`` of ``table``, kept in the table ``<table>_<column>``.

    ``key`` is the unique key of ``table``. A row without a stored value shows ``default``. The view
    ``<table>_with_<column>`` has all columns of ``table`` and this one, as if it stood there.

    An object belongs to its connection. All statements can be part of the caller's transaction.
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        table: str,
        key: str,
        column: str,
        *,
        default: Any = None,
    ) -> None:
        self._connection = connection
        self._names = (table, key, column)
        self._table, self._key, self._column = map(_quoted, self._names)
        self._side = _quoted(f"{table}_{column}")
        self.view = f"{table}_with_{column}"
        self._default = default

    def create(self) -> None:
        """Create the side table, two triggers and the view, unless they exist.

        The triggers let the value follow its row when the row is deleted or its key changes.
        Raises ``ValueError`` if ``table`` has no column ``key`` or still has ``column``.
        """
        table, key, column = self._names
        known = {
            n
            for (n,) in self._connection.execute("SELECT name FROM pragma_table_info(?)", (table,))
        }
        if key not in known or column in known:
            raise ValueError(f"{table!r} must have the column {key!r} and not have {column!r}")
        default = self._connection.execute("SELECT quote(?)", (self._default,)).fetchone()[0]
        # The + takes away a column's type. Without it SQLite would have to reconcile the types of
        # the two keys for each row and could not use the index of the side table.
        statements = (
            f"CREATE TABLE IF NOT EXISTS {self._side} "
            "(key PRIMARY KEY NOT NULL, value) WITHOUT ROWID",
            f"CREATE TRIGGER IF NOT EXISTS {_quoted(f'{table}_{column}_gone')} "
            f"AFTER DELETE ON {self._table} "
            f"BEGIN DELETE FROM {self._side} WHERE key = +OLD.{self._key}; END",
            f"CREATE TRIGGER IF NOT EXISTS {_quoted(f'{table}_{column}_moved')} "
            f"AFTER UPDATE OF {self._key} ON {self._table} "
            f"BEGIN UPDATE {self._side} SET key = NEW.{self._key} "
            f"WHERE key = +OLD.{self._key}; END",
            f"CREATE VIEW IF NOT EXISTS {_quoted(self.view)} AS SELECT t.*, "
            f"CASE WHEN s.key IS NULL THEN {default} ELSE s.value END AS {self._column} "
            f"FROM {self._table} AS t LEFT JOIN {self._side} AS s ON s.key = +t.{self._key}",
        )
        with _all_or_nothing(self._connection):
            for statement in statements:
                self._connection.execute(statement)

    def set_many(self, values: Iterable[tuple[Any, Any]]) -> int:
        """Store ``(key, value)`` pairs, all or none; return how many had a row in the table.

        A key without a row is ignored, as an UPDATE would do. ``None`` is a value like any other
        and hides the default.
        """
        with _all_or_nothing(self._connection):
            stored = self._connection.executemany(
                f"INSERT INTO {self._side} (key, value) SELECT :key, :value "
                f"WHERE EXISTS (SELECT 1 FROM {self._table} AS t WHERE t.{self._key} = :key) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                ({"key": key, "value": value} for key, value in values),
            ).rowcount
        return max(stored, 0)

    def get(self, key: Any) -> Any:
        """The stored value, or the default if there is none."""
        row = self._connection.execute(
            f"SELECT s.value FROM {self._side} AS s WHERE s.key = ?", (key,)
        ).fetchone()
        return self._default if row is None else row[0]
