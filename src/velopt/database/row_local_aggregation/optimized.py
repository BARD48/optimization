"""Add up an array that is stored in a row, inside that row.

Joining a table with the elements of its arrays makes one row per element, each with a copy of the
outer columns. Grouping then has to bring together again what was never apart, often by sorting
everything. A scalar subquery reads the array of one row, folds it, and is done with it.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

FOLDS = ("sum", "min", "max", "avg", "count")


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def sum_in_row(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    array: str,
    *,
    fold: str = "sum",
    where: str = "1",
    parameters: Sequence[Any] | Mapping[str, Any] = (),
) -> list[tuple[Any, ...]]:
    """For each row of ``table``: its ``columns``, then the fold of the JSON ``array`` it holds.

    ``fold`` is one of ``sum``, ``min``, ``max``, ``avg`` and ``count``. JSON ``null`` elements
    are left out, as SQL does. An empty array, an array of nulls and a missing one (NULL) give
    ``None``, and 0 for ``count``. ``where`` is SQL written in the program, never text from a
    user; values go through ``parameters``. The rows come in no promised order.

    Raises ``ValueError`` for a bad name, an unknown fold or no columns, and
    ``sqlite3.OperationalError`` for text that is not JSON.
    """
    if fold not in FOLDS:
        raise ValueError(f"fold must be one of {', '.join(FOLDS)}")
    if not columns:
        raise ValueError("at least one column")
    source = _quoted(table)
    wanted = ", ".join(f"{source}.{_quoted(column)}" for column in columns)
    folded = f"(SELECT {fold}(value) FROM json_each({source}.{_quoted(array)}))"
    return connection.execute(
        f"SELECT {wanted}, {folded} FROM {source} WHERE {where}", parameters
    ).fetchall()
