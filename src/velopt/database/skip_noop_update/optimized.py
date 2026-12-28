"""An update that leaves rows alone whose values are already right.

A database does not compare: an UPDATE rewrites the row, its log entry and its index entries, and
fires its triggers, even if every value stays the same. The comparison belongs in the WHERE clause.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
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
        connection.execute("SAVEPOINT update_changed" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE update_changed" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO update_changed" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE update_changed")
        raise


def update_changed(
    connection: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
) -> int:
    """Set ``columns`` of the rows named by ``key``; return how many rows really changed.

    ``rows`` holds ``(key value, *new values)`` and may be a generator. A key that does not exist
    is ignored. The comparison treats NULL as a value and text exactly, whatever the collation of
    the column. All rows are updated or, on an error, none. Without an open transaction the
    function commits; inside the caller's transaction the caller does.

    Raises ``ValueError`` for a bad name or no columns, ``sqlite3.Error`` for refused values.
    """
    if not columns:
        raise ValueError("at least one column")
    source, names = _quoted(table), [_quoted(column) for column in columns]
    changes = ", ".join(f"{name} = ?" for name in names)
    differs = " OR ".join(f"{source}.{name} COLLATE BINARY IS NOT ?" for name in names)
    sql = f"UPDATE {source} SET {changes} WHERE {source}.{_quoted(key)} = ? AND ({differs})"
    values = ((*new, key_value, *new) for key_value, *new in rows)
    with _all_or_nothing(connection):
        changed = connection.executemany(sql, values).rowcount
    return max(changed, 0)
