"""Load many rows first, build the indexes afterwards, all in one transaction.

Rows arrive in any order, so each one goes to another place of every index, and each index is
searched and changed once per row. An index built at the end sorts all its entries once and
writes them in order. SQLite's schema changes belong to the transaction like any other change:
until the commit, other connections see the old table with its old indexes, and a failure
brings both back.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any


class NotUnique(sqlite3.IntegrityError):
    """The loaded rows break a unique index. ``index`` is its name; nothing was changed."""

    def __init__(self, index: str, reason: Exception) -> None:
        super().__init__(f"index {index}: {reason}")
        self.index = index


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
        connection.execute("SAVEPOINT load_then_index" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE load_then_index" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO load_then_index" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE load_then_index")
        raise


def load_then_index(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    replace: bool = False,
) -> int:
    """Add ``rows`` to ``table`` and return how many there were. ``replace`` empties it first.

    ``rows`` may be a generator and is never held as a whole. The indexes made with ``CREATE
    INDEX`` are dropped, built again from their own definitions after the load, and the planner's
    statistics of the table are refreshed. Indexes that belong to a ``PRIMARY KEY`` or ``UNIQUE``
    constraint cannot be taken away and are kept up to date row by row.

    All or nothing: after any error, one raised by ``rows`` included, rows and indexes are as they
    were. Without an open transaction the function commits; otherwise the caller does. Raises
    :class:`NotUnique` when the rows break a unique index, ``sqlite3.Error`` for a refused row,
    ``ValueError`` for a bad name or no columns.
    """
    if not columns:
        raise ValueError("at least one column")
    target, names = _quoted(table), ", ".join(map(_quoted, columns))
    marks = ", ".join("?" * len(columns))
    with _all_or_nothing(connection):
        indexes = connection.execute(
            "SELECT name, sql FROM main.sqlite_master"
            " WHERE type = 'index' AND tbl_name = ? COLLATE NOCASE AND sql IS NOT NULL"
            " ORDER BY rowid",
            (table,),
        ).fetchall()
        for name, _ in indexes:  # from the schema, where any character is allowed in a name
            escaped = name.replace('"', '""')
            connection.execute(f'DROP INDEX main."{escaped}"')
        if replace:
            connection.execute(f"DELETE FROM main.{target}")
        loaded = connection.executemany(
            f"INSERT INTO main.{target} ({names}) VALUES ({marks})", rows
        ).rowcount
        for name, definition in indexes:
            try:
                connection.execute(definition)
            except sqlite3.IntegrityError as error:
                raise NotUnique(name, error) from error
        connection.execute(f"ANALYZE main.{target}")
    return max(loaded, 0)
