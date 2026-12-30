"""Many keyed updates in a few statements.

One UPDATE per row means one statement, and with a database server one round trip, per row. One
UPDATE can take all the new values at once: they form a small table of their own, and the
statement joins it with the real one. The key decides which row gets which values.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import islice
from typing import Any


@dataclass(frozen=True)
class Updated:
    """How many rows were updated, which input keys no row has, and the statements it took."""

    updated: int
    missing: list[Any]
    statements: int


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
        connection.execute("SAVEPOINT update_many" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE update_many" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO update_many" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE update_many")
        raise


def update_many(
    connection: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    rows_per_statement: int = 200,
) -> Updated:
    """Set ``columns`` of the row whose ``key`` is the first value of each input row.

    ``rows`` holds ``(key value, *new values)`` and may be a generator. Values keep their types:
    they travel as parameters and are stored exactly as a single UPDATE would store them. The
    connection's limit on parameters is respected, whatever ``rows_per_statement`` says.

    Every key must be in the input once and in the table at most once. If one row would be hit
    twice, it could not be said which values win, so that is a ``ValueError``. Keys that no row
    has are returned, in the order of the input, and are no error.

    All rows are updated or, after any error, none. Without an open transaction the function
    commits; inside the caller's transaction the caller does. Raises ``ValueError`` for a bad
    name, no columns, a repeated column or a row of the wrong length, ``sqlite3.Error`` for
    refused values.
    """
    if not columns or len({*columns, key}) != len(columns) + 1:
        raise ValueError("columns must be different names, and not the key")
    if rows_per_statement < 1:
        raise ValueError("rows_per_statement must be at least 1")
    target, width = _quoted(table), len(columns) + 1
    allowed = connection.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // width
    size = max(1, min(rows_per_statement, allowed))
    changes = ", ".join(f"{_quoted(name)} = new.column{n}" for n, name in enumerate(columns, 2))
    match = f"{target}.{_quoted(key)} = new.column1"
    mark = f"({', '.join('?' * width)})"

    source = iter(rows)
    given: set[Any] = set()
    hit: set[Any] = set()
    missing: list[Any] = []
    statements = 0
    with _all_or_nothing(connection):
        while batch := list(islice(source, size)):
            for row in batch:
                if len(row) != width:
                    raise ValueError(f"{len(row)} values for a key and {len(columns)} columns")
                if row[0] in given:
                    raise ValueError(f"the key {row[0]!r} is in the input twice")
                given.add(row[0])
            values = f"(VALUES {', '.join([mark] * len(batch))}) AS new"
            updated = connection.execute(
                f"UPDATE {target} SET {changes} FROM {values} WHERE {match}"
                f" RETURNING {_quoted(key)}",
                [value for row in batch for value in row],
            ).fetchall()
            statements += 1
            absent: list[Any] = []
            if len(updated) < len(batch):
                keys = [row[0] for row in batch]
                found = connection.execute(
                    f"SELECT EXISTS (SELECT 1 FROM {target} WHERE {match})"
                    f" FROM (VALUES {', '.join(['(?)'] * len(keys))}) AS new",
                    keys,
                ).fetchall()
                statements += 1
                absent = [one for one, (is_there,) in zip(keys, found, strict=True) if not is_there]
            before = len(hit)
            hit.update(stored for (stored,) in updated)
            # Equal for the database but not for Python: 7 and "7", or text that ignores case.
            if not len(hit) - before == len(updated) == len(batch) - len(absent):
                raise ValueError(
                    "two keys of the input, or two rows of the table, are the same key"
                )
            missing += absent
    return Updated(len(hit), missing, statements)
