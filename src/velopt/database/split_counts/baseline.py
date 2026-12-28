"""The usual way: one pass over the table with a conditional count for each question."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any


def count_each(
    connection: sqlite3.Connection,
    table: str,
    conditions: Mapping[str, str],
    parameters: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    """Every condition is tried on every row, and every row has to be opened for that."""
    if not conditions:
        return {}
    counts = (f"count(CASE WHEN {sql} THEN 1 END)" for sql in conditions.values())
    row = connection.execute(
        f'SELECT {", ".join(counts)} FROM "{table}"', parameters or {}
    ).fetchone()
    return dict(zip(conditions, row, strict=True))
