"""The best few rows of every group, ranked where the rows are.

To rank rows, their group, their score and their key are enough. A window function numbers them
inside the database; the wide columns are read, and sent, for the winners only.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def top_per_group(
    connection: sqlite3.Connection,
    table: str,
    *,
    group: str,
    order_by: str,
    key: str,
    columns: Sequence[str],
    limit: int,
    groups: Sequence[Any] | None = None,
) -> dict[Any, list[tuple[Any, ...]]]:
    """``{group: rows}`` with the ``limit`` rows of highest ``order_by`` in each group.

    Rows come best first. NULL counts as lowest, and equal rows are sorted by the unique ``key``
    from low to high, so the winners are always the same.

    Without ``groups`` the result has every group that occurs in the table, in ascending order, a
    group of NULL included. With ``groups`` it has exactly those, in the given order, and an empty
    list for one without rows; they are matched as Python values, and ``None`` is refused.

    An index on ``(group, order_by, key)`` spares the sort. Raises ``ValueError`` for bad names, no
    columns or a limit below 1.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if not columns:
        raise ValueError("at least one column")
    source, group_, order, key_ = map(_quoted, (table, group, order_by, key))
    shown = ", ".join(f"t.{_quoted(name)}" for name in columns)
    result: dict[Any, list[tuple[Any, ...]]] = {}
    values: dict[str, Any] = {"limit": limit}
    chosen = ""
    if groups is not None:
        result = {name: [] for name in groups}
        if None in result:
            raise ValueError("a group of NULL cannot be asked for; leave groups out")
        if not result:
            return result
        marks = {f"group_{number}": name for number, name in enumerate(result)}
        values.update(marks)
        chosen = f"WHERE {source}.{group_} IN ({', '.join(f':{mark}' for mark in marks)})"
    sql = f"""
        WITH ranked AS (
            SELECT {source}.{key_} AS item, {source}.{group_} AS owner, row_number() OVER (
                PARTITION BY {source}.{group_} ORDER BY {source}.{order} DESC, {source}.{key_}
            ) AS place
            FROM {source} {chosen}
        )
        SELECT ranked.owner, {shown}
        FROM ranked CROSS JOIN {source} AS t ON t.{key_} = ranked.item
        WHERE ranked.place <= :limit
        ORDER BY ranked.owner, ranked.place
    """
    cursor = connection.cursor()
    cursor.row_factory = None
    for owner, *row in cursor.execute(sql, values):
        result.setdefault(owner, []).append(tuple(row))
    return result
