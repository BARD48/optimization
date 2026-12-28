"""Rows in which either of two columns has a value, newest first.

No index is sorted by "sender or receiver". So the database collects every match, sorts them all
and keeps twenty. Asked as two questions, each has an index that delivers its matches in the wanted
order; the two sorted streams are merged and the reading stops after the twentieth row.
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


def either_column(
    connection: sqlite3.Connection,
    table: str,
    first: str,
    second: str,
    value: Any,
    *,
    key: str,
    order_by: str,
    columns: Sequence[str] = (),
    limit: int | None = None,
) -> list[Any]:
    """Rows ``(key, order_by, *columns)`` where ``first`` or ``second`` equals ``value``.

    The highest ``order_by`` comes first, NULL last, and equal ones are sorted by ``key``, also
    from high to low. A row that matches in both columns comes once. ``value=None`` matches
    nothing, as in SQL.

    To stop early it needs two indexes: ``(first, order_by, key)`` and ``(second, order_by, key)``.
    Raises ``ValueError`` for a bad name or a negative limit.
    """
    if limit is not None and limit < 0:
        raise ValueError("limit must not be negative")
    source, first_, second_ = _quoted(table), _quoted(first), _quoted(second)
    shown = ", ".join(f"{source}.{_quoted(name)}" for name in (key, order_by, *columns))
    # The second question leaves out what the first has found; IS NOT keeps rows with a NULL there.
    sql = f"""
        SELECT {shown} FROM {source} WHERE {source}.{first_} = :value
        UNION ALL
        SELECT {shown} FROM {source}
        WHERE {source}.{second_} = :value AND {source}.{first_} IS NOT :value
        ORDER BY 2 DESC, 1 DESC LIMIT :limit
    """
    rows = connection.execute(sql, {"value": value, "limit": -1 if limit is None else limit})
    return rows.fetchall()
