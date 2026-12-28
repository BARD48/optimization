"""The usual way: one flat join, and the parent's columns with every child."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

Row = tuple[Any, ...]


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
    """The same pairs. Every child brings its own copy of the parent's values."""
    shown = [f'p."{key}"']
    shown += [f'c."{name}"' for name in child_columns]
    shown += [f'p."{name}"' for name in parent_columns]
    rows = connection.execute(
        f"""
        SELECT {", ".join(shown)}
        FROM (SELECT * FROM "{children}" WHERE {where}) AS c
        LEFT JOIN "{parents}" AS p ON p."{key}" = c."{foreign_key}"
        ORDER BY c."{order_by}"
        """,
        parameters or {},
    )
    split = 1 + len(child_columns)
    return [(row[1:split], None if row[0] is None else row[split:]) for row in rows]
