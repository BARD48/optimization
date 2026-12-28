"""Insert rows with one prepared statement in one transaction.

A commit makes the database secure its work on the disk. Done once per row, that is most of the
cost of a load. Done once, it is paid once, and a failure in the middle leaves nothing behind.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any


class InsertError(sqlite3.DatabaseError):
    """A row was refused. ``row`` is its position, from 0; the database's error is the cause."""

    def __init__(self, row: int, reason: Exception) -> None:
        super().__init__(f"row {row}: {reason}")
        self.row = row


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
        connection.execute("SAVEPOINT insert_many" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE insert_many" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO insert_many" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE insert_many")
        raise


def insert_many(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
) -> int:
    """Insert ``rows`` into ``columns`` of ``table`` and return how many there were.

    ``rows`` may be a generator; it is read one row at a time and never held. All rows go in, or
    none: on any error, one raised by the generator included, the table is as it was. Without an
    open transaction the function commits; inside the caller's transaction the caller does, and
    what it did before stays.

    Raises :class:`InsertError` naming the row the database refused, ``ValueError`` for a name
    that is not a plain identifier or an empty column list. Not for several threads at once on
    one connection.
    """
    if not columns:
        raise ValueError("at least one column")
    names = ", ".join(map(_quoted, columns))
    marks = ", ".join("?" * len(columns))
    count = 0
    at: int | None = None

    def numbered() -> Iterator[Sequence[Any]]:
        nonlocal at, count
        for position, row in enumerate(rows):
            at = position
            yield row
            at, count = None, position + 1  # from here on, an error is the source's own

    sql = f"INSERT INTO {_quoted(table)} ({names}) VALUES ({marks})"
    with _all_or_nothing(connection):
        try:
            connection.executemany(sql, numbered())
        except sqlite3.Error as error:
            if at is None:
                raise
            raise InsertError(at, error) from error
    return count
