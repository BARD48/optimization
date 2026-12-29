"""Unpack a large stored value once for each row, however many expressions read it.

PostgreSQL keeps a long array, ``jsonb``, text search vector or text compressed, mostly in a table
of its own. The row holds a pointer. Every operator or function that looks into the value fetches
and unpacks all of it, so a score with eight terms unpacks the same value eight times.

A copy in memory needs two things. A subquery that the planner does not merge back, here a lateral
one with ``OFFSET 0``; and in it an expression that *computes* a new value. ``SELECT words`` or a
cast to the same type hands the pointer on, unchanged and packed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

import psycopg

Kind = Literal["array", "jsonb", "text", "bytea", "tsvector"]

# Each gives the same value as its column, NULL included, and has to build it anew. Some obvious
# candidates do not: ``jsonb || '{}'`` turns ``5`` into ``[5, {}]``, ``array_cat(NULL, '{}')`` is
# an empty array, and ``words[:]`` moves the lower bound to 1.
_COPY = {
    "array": "CASE WHEN {c} IS NOT NULL THEN array_cat({c}, '{{}}') END",
    "jsonb": "jsonb_path_query_first({c}, '$')",
    "text": "{c} || ''",
    "bytea": "{c} || ''::bytea",
    "tsvector": "{c} || ''::tsvector",
}


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def unpacked_query(
    table: str,
    select: str,
    *,
    copies: Mapping[str, Kind],
    where: str = "true",
    then: str = "true",
    tail: str = "",
) -> str:
    """A query over ``table`` whose expressions can read unpacked copies of some columns.

    ``copies`` names the columns and their kind; write ``unpacked.<column>`` for a copy in
    ``select``, ``then`` and ``tail``. ``text`` is for ``text`` and ``varchar`` (the copy is
    ``text``), not for ``char(n)``, whose trailing blanks it would drop.

    ``where`` holds the conditions that need no copy. They are applied to the table first, so only
    rows that pass are unpacked, and they can use indexes; name a copied column there as
    ``<table>.<column>``. ``then`` holds the conditions on the copies. ``tail`` is ``ORDER BY``,
    ``LIMIT`` and the like.

    All of it is SQL written in the program, never text from a user; values go in as placeholders.
    Raises ``ValueError`` for a bad name, an unknown kind or no copies.
    """
    if not copies:
        raise ValueError("at least one column to copy")
    source = _quoted(table)
    made = []
    for column, kind in copies.items():
        if kind not in _COPY:
            raise ValueError(f"kind must be one of {', '.join(_COPY)}")
        name = _quoted(column)
        made.append(f"{_COPY[kind].format(c=f'{source}.{name}')} AS {name}")
    return (
        f"SELECT {select} FROM {source} "
        f"CROSS JOIN LATERAL (SELECT {', '.join(made)} OFFSET 0) AS unpacked "
        f"WHERE ({where}) AND ({then}) {tail}"
    )


def unpacked_rows(
    connection: psycopg.Connection[Any],
    table: str,
    select: str,
    *,
    copies: Mapping[str, Kind],
    where: str = "true",
    then: str = "true",
    tail: str = "",
    params: Sequence[Any] | Mapping[str, Any] | None = None,
) -> list[Any]:
    """The rows of :func:`unpacked_query`, run on ``connection``."""
    query = unpacked_query(table, select, copies=copies, where=where, then=then, tail=tail)
    return connection.execute(query, params).fetchall()
