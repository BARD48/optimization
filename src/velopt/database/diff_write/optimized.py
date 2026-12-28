"""Make the children of a parent equal to a list, and write only what differs.

Saving a form with a list inside is often "delete all, insert all". That rewrites rows that did not
change, with all their index entries. Reading the current rows and comparing by key costs one short
query and leaves only the real changes to write.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any, NamedTuple


class Changes(NamedTuple):
    """How many rows were written, and why."""

    inserted: int
    updated: int
    deleted: int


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
        connection.execute("SAVEPOINT sync_children" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE sync_children" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO sync_children" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE sync_children")
        raise


def _same(stored: list[Any], wanted: list[Any]) -> bool:
    """Equal in value and type: Python calls 1, 1.0 and True equal, a table keeps them apart."""
    return stored == wanted and [*map(type, stored)] == [*map(type, wanted)]


def sync_children(
    connection: sqlite3.Connection,
    table: str,
    parent_column: str,
    parent: Any,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    order_column: str | None = None,
) -> Changes:
    """Make the rows of ``table`` that belong to ``parent`` equal to ``rows``.

    ``columns`` starts with the key that identifies a child within its parent, and each row has a
    value for each column. With ``order_column`` the position in ``rows``, from 0, is stored there.
    Rows of other parents are never touched. Columns that are not named keep their value in rows
    that stay and get their default in new ones.

    Everything happens in one transaction, or in the caller's if one is open. Raises ``ValueError``
    for bad names, a row of the wrong length, and a key that is ``None`` or occurs twice.
    """
    if not columns:
        raise ValueError("columns must start with the key of a child")
    names = [*columns, *([order_column] if order_column is not None else [])]
    key, *others = map(_quoted, names)
    wanted: dict[Any, list[Any]] = {}
    for position, row in enumerate(rows):
        if len(row) != len(columns):
            raise ValueError(f"row {position} has {len(row)} values for {len(columns)} columns")
        if row[0] is None or row[0] in wanted:
            raise ValueError(f"row {position}: the key {row[0]!r} is missing or used twice")
        wanted[row[0]] = [*row[1:], *([position] if order_column is not None else [])]

    source, owner = _quoted(table), _quoted(parent_column)
    this_row = f"WHERE {source}.{owner} = ? AND {source}.{key} = ?"
    shown = ", ".join(f"{source}.{name}" for name in (key, *others))
    cursor = connection.cursor()
    cursor.row_factory = None
    with _all_or_nothing(connection):
        current = {
            row[0]: list(row[1:])
            for row in cursor.execute(
                f"SELECT {shown} FROM {source} WHERE {source}.{owner} = ?", (parent,)
            )
        }
        gone = [(parent, old) for old in current if old not in wanted]
        changed = [
            (*values, parent, child)
            for child, values in wanted.items()
            if child in current and not _same(current[child], values)
        ]
        new = [(parent, child, *values) for child, values in wanted.items() if child not in current]
        cursor.executemany(f"DELETE FROM {source} {this_row}", gone)
        if others:
            assignments = ", ".join(f"{name} = ?" for name in others)
            cursor.executemany(f"UPDATE {source} SET {assignments} {this_row}", changed)
        marks = ", ".join("?" * (len(names) + 1))
        cursor.executemany(
            f"INSERT INTO {source} ({', '.join((owner, key, *others))}) VALUES ({marks})", new
        )
    return Changes(len(new), len(changed), len(gone))
