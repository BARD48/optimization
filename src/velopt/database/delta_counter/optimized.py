"""A counter made of a total and the changes since.

Counting the rows each time gets slower with every row. Keeping one number per key means that all
writers of that key wait for the same row. Here a writer only appends its change; a reader adds the
few open changes to the total, and now and then a fold moves the changes into the total.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table name: {name!r}")
    return f'"{name}"'


@contextmanager
def _all_or_nothing(connection: sqlite3.Connection) -> Iterator[None]:
    """A transaction of its own, or a savepoint when the caller has one open."""
    nested = connection.in_transaction
    try:
        connection.execute("SAVEPOINT delta_counter" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE delta_counter" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO delta_counter" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE delta_counter")
        raise


class DeltaCounter:
    """Counts whole numbers for each key in the tables ``<name>_totals`` and ``<name>_deltas``.

    ``value(key)`` always equals the sum of all committed ``add`` calls for that key, whether a
    fold has run, is running or was interrupted. An object belongs to its connection; other
    threads and processes use their own on the same database.
    """

    def __init__(self, connection: sqlite3.Connection, name: str = "counter") -> None:
        self._connection = connection
        self._totals = _quoted(f"{name}_totals")
        self._deltas = _quoted(f"{name}_deltas")
        self._by_key = _quoted(f"{name}_deltas_key")

    def create(self) -> None:
        """Create the two tables unless they exist."""
        with _all_or_nothing(self._connection):
            for sql in (
                f"CREATE TABLE IF NOT EXISTS {self._totals} "
                "(key PRIMARY KEY NOT NULL, total INTEGER NOT NULL) WITHOUT ROWID",
                f"CREATE TABLE IF NOT EXISTS {self._deltas} (id INTEGER PRIMARY KEY, "
                "key NOT NULL, amount INTEGER NOT NULL CHECK (typeof(amount) = 'integer'))",
                f"CREATE INDEX IF NOT EXISTS {self._by_key} ON {self._deltas} (key, amount)",
            ):
                self._connection.execute(sql)

    def add(self, key: Any, amount: int = 1) -> None:
        """Append a change, which may be negative. It becomes visible with the caller's commit.

        Call it in the transaction that writes the counted row, so that both count or neither.
        """
        self._connection.execute(
            f"INSERT INTO {self._deltas} (key, amount) VALUES (?, ?)", (key, amount)
        )

    def value(self, key: Any) -> int:
        """The total and the open changes, read by one statement; 0 for an unknown key."""
        row = self._connection.execute(
            f"SELECT coalesce((SELECT total FROM {self._totals} WHERE key = ?), 0)"
            f" + coalesce((SELECT sum(amount) FROM {self._deltas} WHERE key = ?), 0)",
            (key, key),
        ).fetchone()
        return int(row[0])

    def fold(self) -> int:
        """Move all open changes into the totals; return how many there were.

        One transaction, so a crash leaves either the changes or the new totals, never both. It
        joins the caller's transaction if one is open. Two folds at the same time run one after the
        other, and the second finds nothing to do.
        """
        with _all_or_nothing(self._connection):
            self._connection.execute(
                f"INSERT INTO {self._totals} (key, total) "
                f"SELECT key, sum(amount) FROM {self._deltas} WHERE true GROUP BY key "
                "ON CONFLICT (key) DO UPDATE SET total = total + excluded.total"
            )
            return self._connection.execute(f"DELETE FROM {self._deltas}").rowcount
