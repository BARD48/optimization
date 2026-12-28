"""The usual way: delete all children, then insert the list again."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any

from velopt.database.diff_write.optimized import Changes


def sync_children(
    connection: sqlite3.Connection,
    table: str,
    parent_column: str,
    parent: Any,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    order_column: str | None = None,
) -> Changes:
    """The same table afterwards, with every row written twice: removed and created."""
    names = [parent_column, *columns, *([order_column] if order_column is not None else [])]
    listed = ", ".join(f'"{name}"' for name in names)
    values = [
        (parent, *row, *([position] if order_column is not None else []))
        for position, row in enumerate(rows)
    ]
    outside = not connection.in_transaction
    try:
        deleted = connection.execute(
            f'DELETE FROM "{table}" WHERE "{parent_column}" = ?', (parent,)
        ).rowcount
        connection.executemany(
            f'INSERT INTO "{table}" ({listed}) VALUES ({", ".join("?" * len(names))})', values
        )
    except BaseException:
        if outside:
            connection.rollback()
        raise
    if outside:
        connection.commit()
    return Changes(len(values), 0, deleted)
