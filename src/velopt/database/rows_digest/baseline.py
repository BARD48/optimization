"""The usual way: fetch all rows of both tables and compare them."""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Sequence
from typing import Any

from velopt.database.rows_digest.optimized import Differences


def compare_by_fetching(
    left: sqlite3.Connection,
    right: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
) -> Differences:
    """Exact, and every row of both sides is sent for it."""
    names = ", ".join(f'"{name}"' for name in (key, *columns))
    sent = 0
    sides = []
    for connection in (left, right):
        rows: dict[Any, Counter[Any]] = {}
        for found, *values in connection.execute(f'SELECT {names} FROM "{table}" ORDER BY "{key}"'):
            # The types belong to the row: for Python, 1 and 1.0 are equal.
            typed = tuple((type(value), value) for value in (found, *values))
            rows.setdefault(found, Counter())[typed] += 1
            sent += 1
        sides.append(rows)
    mine, yours = sides
    return Differences(
        [found for found in mine if found not in yours],
        [found for found in yours if found not in mine],
        [found for found in mine if found in yours and mine[found] != yours[found]],
        sent,
    )
