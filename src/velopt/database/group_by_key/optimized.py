"""Add up the children by their parent's key first, then join the parent's wide columns.

A query that shows documents with the number and size of their parts often groups by everything it
shows, long texts included. The server then hashes or sorts those texts, once for every part.

PostgreSQL drops the other columns from the grouping by itself only when it can prove that they
follow from the key: all of them are of one table whose primary key (from version 18 also a unique
index over ``NOT NULL`` columns) is in the list. It cannot for a table without a declared key, for
one whose unique column may be NULL, or for the result of a subquery it does not merge. Grouping the
children alone needs no proof: the grouping key is one narrow column, and the wide columns are read
once for each parent, after the work is done.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def aggregated_query(
    parent: str,
    child: str,
    *,
    key: str,
    child_key: str,
    columns: Sequence[str],
    aggregates: Mapping[str, tuple[str, str]],
    where: str = "true",
) -> str:
    """Each row of ``parent`` with ``columns`` and values folded from its rows in ``child``.

    ``aggregates`` maps a column of the result to an SQL aggregate over the child rows, written
    with the alias ``c``, and the value for a parent without children: ``("sum(c.bytes)", "0")``,
    ``("max(c.day)", "NULL")``. ``where`` is a condition on the parent, alias ``p``. It is used
    twice, also to leave out the children of other parents, so values go in as ``%(name)s``.
    The rows are sorted by ``key``, which must be unique and not NULL in ``parent``.

    All of it is SQL written in the program, never text from a user. Raises ``ValueError`` for a
    bad name, no columns, no aggregates or ``%s`` in ``where``.
    """
    if not columns or not aggregates:
        raise ValueError("at least one column and one aggregate")
    if "%s" in where:
        raise ValueError("where is used twice: name its parameters, %(name)s")
    above, below = _quoted(parent), _quoted(child)
    key_, child_key_ = _quoted(key), _quoted(child_key)
    shown = [f"p.{_quoted(name)}" for name in columns]
    folded = []
    for name, (expression, empty) in aggregates.items():
        folded.append(f"{expression} AS {_quoted(name)}")
        shown.append(f"coalesce(a.{_quoted(name)}, {empty}) AS {_quoted(name)}")
    chosen = ""
    if where != "true":
        chosen = f"WHERE c.{child_key_} IN (SELECT p.{key_} FROM {above} AS p WHERE {where}) "
    return (
        f"SELECT {', '.join(shown)} FROM {above} AS p LEFT JOIN ("
        f"SELECT c.{child_key_} AS velopt_key, {', '.join(folded)} FROM {below} AS c "
        f"{chosen}GROUP BY c.{child_key_}"
        f") AS a ON a.velopt_key = p.{key_} WHERE {where} ORDER BY p.{key_}"
    )


def aggregated_rows(
    connection: psycopg.Connection[Any],
    parent: str,
    child: str,
    *,
    key: str,
    child_key: str,
    columns: Sequence[str],
    aggregates: Mapping[str, tuple[str, str]],
    where: str = "true",
    params: Mapping[str, Any] | None = None,
) -> list[Any]:
    """The rows of :func:`aggregated_query`, run on ``connection``."""
    query = aggregated_query(
        parent,
        child,
        key=key,
        child_key=child_key,
        columns=columns,
        aggregates=aggregates,
        where=where,
    )
    return connection.execute(query, params).fetchall()
