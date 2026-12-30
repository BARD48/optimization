"""Children with their parents, where each parent is fetched one time.

A flat join sends the parent's columns again with every child, and every copy becomes a new object.
Two queries, one for the children and one for the parents they mention, send each value once. Both
run in one read transaction, so the two answers belong to the same moment.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

Row = tuple[Any, ...]


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


@contextmanager
def _one_moment(connection: sqlite3.Connection) -> Iterator[None]:
    """Reads inside see one state of the database. An open transaction already gives that."""
    if connection.in_transaction:
        yield
        return
    try:
        connection.execute("BEGIN")
        yield
    finally:
        if connection.in_transaction:
            connection.execute("COMMIT")


def children_with_parents(
    connection: sqlite3.Connection,
    parents: str,
    children: str,
    *,
    key: str,
    foreign_key: str,
    parent_columns: Sequence[str],
    child_columns: Sequence[str],
    order_by: str = "id",
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[tuple[Row, Row | None]]:
    """``(child row, parent row)`` for the children that meet ``where``, sorted by ``order_by``.

    Children of one parent get the very same parent tuple. A child whose parent does not exist, or
    whose reference is NULL, gets ``None``. ``order_by`` is a column of ``children``; use a unique
    one for a fixed order. ``where`` is a condition over ``children``, SQL written in the program
    and never text from a user; values go in as ``:name`` through ``parameters``.

    ``key`` and ``foreign_key`` are matched as Python values, so both columns must hold the same
    type. Raises ``ValueError`` for a bad name or an empty column list.
    """
    if not parent_columns or not child_columns:
        raise ValueError("at least one column of the parents and one of the children")
    parents_, children_, reference = map(_quoted, (parents, children, foreign_key))
    child_list = ", ".join(
        f"{children_}.{name}" for name in (reference, *map(_quoted, child_columns))
    )
    parent_list = ", ".join(f"p.{_quoted(name)}" for name in (key, *parent_columns))
    values = parameters or {}
    cursor = connection.cursor()
    cursor.row_factory = None  # plain tuples, whatever the connection makes for others
    with _one_moment(connection):
        rows = cursor.execute(
            f"SELECT {child_list} FROM {children_} WHERE {where} "
            f"ORDER BY {children_}.{_quoted(order_by)}",
            values,
        ).fetchall()
        found = cursor.execute(
            f"SELECT {parent_list} FROM {parents_} AS p WHERE p.{_quoted(key)} IN "
            f"(SELECT {children_}.{reference} FROM {children_} WHERE {where})",
            values,
        )
        by_key = {row[0]: row[1:] for row in found}
    return [(row[1:], by_key.get(row[0])) for row in rows]
