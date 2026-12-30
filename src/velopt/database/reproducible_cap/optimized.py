"""A ``LIMIT`` that returns the same rows on every run.

``ORDER BY score LIMIT 20`` does not say which of several rows with the twentieth score belong to
the answer. The database takes those it meets first, and that depends on the plan: a new index,
fresh statistics or another version may change it. With a unique key at the end of the order there
is exactly one answer.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


class NoUniqueKey(ValueError):
    """The table has no key that is unique and never NULL, so no order over it is total."""


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def _unique_key(connection: sqlite3.Connection, table: str) -> list[str]:
    """The primary key, or the columns of another unique index over columns without NULL."""
    described = connection.execute(
        'SELECT name, upper(type), "notnull", pk FROM pragma_table_info(?)', (table,)
    ).fetchall()
    key = [name for name, _, _, pk in sorted(described, key=lambda c: c[3]) if pk]
    if (
        len(key) == 1
        and next(kind for name, kind, _, _ in described if name == key[0]) == "INTEGER"
    ):
        return key  # the row's own number; every other primary key may hold NULL, repeatedly
    never_null = {name for name, _, not_null, _ in described if not_null}
    if key and never_null.issuperset(key):
        return key
    indexes = connection.execute(
        'SELECT name FROM pragma_index_list(?) WHERE "unique" AND NOT partial ORDER BY name',
        (table,),
    ).fetchall()
    for (index,) in indexes:
        columns = [
            name
            for (name,) in connection.execute(
                "SELECT name FROM pragma_index_info(?) ORDER BY seqno", (index,)
            )
        ]
        if never_null.issuperset(columns):  # an expression has the name None and never fits
            return columns
    raise NoUniqueKey(f"{table} has no primary or unique key without NULL")


def stable_limit(
    connection: sqlite3.Connection,
    table: str,
    limit: int,
    *,
    order: Sequence[str] = (),
    columns: Sequence[str] = (),
    where: str = "1",
    parameters: Sequence[Any] | Mapping[str, Any] = (),
) -> list[tuple[Any, ...]]:
    """The first ``limit`` rows of ``table`` in a total order.

    ``order`` names columns, with ``-`` in front for descending (``["-score", "name"]``). The
    table's unique key is added at the end, in the direction of the last column, so that an index
    on the same columns can still deliver the order. ``columns`` defaults to all. ``where`` is SQL
    written in the program, never text from a user; values go through ``parameters``.

    The same data gives the same rows in the same order, whatever plan is used. Raises
    :class:`NoUniqueKey` when the table has no such key, ``ValueError`` for a bad name or a limit
    below zero.
    """
    if limit < 0:
        raise ValueError("limit must not be negative")
    source = _quoted(table)
    key = _unique_key(connection, table)
    direction = " DESC" if order and order[-1].startswith("-") else ""
    named = {name.removeprefix("-") for name in order}
    terms = [
        f"{source}.{_quoted(name.removeprefix('-'))}{' DESC' if name.startswith('-') else ''}"
        for name in order
    ]
    terms += [f"{source}.{_quoted(name)}{direction}" for name in key if name not in named]
    wanted = ", ".join(f"{source}.{_quoted(name)}" for name in columns) or "*"
    sql = f"SELECT {wanted} FROM {source} WHERE {where} ORDER BY {', '.join(terms)} LIMIT {limit:d}"
    return connection.execute(sql, parameters).fetchall()
