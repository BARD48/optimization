"""The usual way: paste a copy of the query into a tool, with values typed by hand."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from velopt.database.capture_statements.optimized import Captured, PlanStep


def explain_pasted(connection: sqlite3.Connection, statements: Iterable[str]) -> list[Captured]:
    """Explains exactly what it is given, which is not always what the program sends."""
    explained = []
    for sql in statements:
        depths = {0: -1}
        steps = []
        for number, parent, _, detail in connection.execute(f"EXPLAIN QUERY PLAN {sql}"):
            depths[number] = depths.get(parent, -1) + 1
            steps.append(PlanStep(depths[number], detail))
        explained.append(Captured(sql, (), tuple(steps)))
    return explained
