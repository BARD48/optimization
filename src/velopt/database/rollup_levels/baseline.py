"""The usual way: count and add up all items whenever the total is wanted."""

from __future__ import annotations

import sqlite3

from velopt.database.rollup_levels.optimized import Rollup


def full_total(connection: sqlite3.Connection, rollup: Rollup) -> tuple[int, int | float]:
    """Always right, and as slow as the table is long."""
    count, amount = connection.execute(
        f'SELECT count(*), coalesce(sum("{rollup.amount}"), 0) FROM "{rollup.items}"'
    ).fetchone()
    return count, amount
