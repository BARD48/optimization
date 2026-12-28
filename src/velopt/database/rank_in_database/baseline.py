"""The usual way: fetch the candidates, then group, sort and cut in Python."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any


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
    """Every row travels to the client with all its columns, and most are dropped there."""
    shown = ", ".join(f'"{name}"' for name in (group, order_by, *columns))
    candidates: dict[Any, list[Any]] = {name: [] for name in groups or ()}
    for owner, *row in connection.execute(
        f'SELECT {shown} FROM "{table}" ORDER BY "{group}", "{key}"'
    ):
        if groups is None or owner in candidates:
            candidates.setdefault(owner, []).append(row)
    for rows in candidates.values():
        rows.sort(key=lambda row: (row[0] is not None, row[0]), reverse=True)
    return {owner: [tuple(row[1:]) for row in rows[:limit]] for owner, rows in candidates.items()}
