"""The usual way, after some years: read, then find out that nobody may see it."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def load_if_needed(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    needed: bool,
    order_by: str,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[Any]:
    """The rows are always read, and dropped when they are not needed."""
    shown = ", ".join(f'"{column}"' for column in columns)
    rows = connection.execute(
        f'SELECT {shown} FROM "{table}" WHERE {where} ORDER BY "{order_by}"', parameters or {}
    ).fetchall()
    if not needed:
        return []
    return rows
