"""The usual way: OR in the condition, then sort and cut."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any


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
    """Both indexes may be used to find the matches, but every match is opened and sorted."""
    shown = ", ".join(f'"{name}"' for name in (key, order_by, *columns))
    rows = connection.execute(
        f"""
        SELECT {shown} FROM "{table}" WHERE "{first}" = :value OR "{second}" = :value
        ORDER BY "{order_by}" DESC, "{key}" DESC LIMIT :limit
        """,
        {"value": value, "limit": -1 if limit is None else limit},
    )
    return rows.fetchall()
