"""The usual way: build a small copy of the data and time the write there."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from typing import Any, TypeVar

from velopt.measurement.rolled_back_write.optimized import RolledBackCost

R = TypeVar("R")


def toy_copy(connection: sqlite3.Connection, rows: int) -> sqlite3.Connection:
    """The schema of ``connection`` in memory, with the first ``rows`` rows of every table."""
    copy = sqlite3.connect(":memory:")
    schema = connection.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL"
        " AND name NOT LIKE 'sqlite%' ORDER BY type != 'table'"
    ).fetchall()
    for kind, name, sql in schema:
        copy.execute(sql)
        if kind == "table":
            found = connection.execute(f'SELECT * FROM "{name}" LIMIT ?', (rows,)).fetchall()
            if found:
                marks = ", ".join("?" * len(found[0]))
                copy.executemany(f'INSERT INTO "{name}" VALUES ({marks})', found)
    copy.commit()
    return copy


def measure_on_copy(
    connection: sqlite3.Connection,
    write: Callable[[Any], R],
    *,
    repeats: int = 3,
    sample_rows: int = 100,
    clock: Callable[[], float] = time.perf_counter,
) -> RolledBackCost[R]:
    """Time ``write`` on a fresh toy copy for every repetition."""
    seconds, results, changed = [], [], 0
    for _ in range(repeats):
        copy = toy_copy(connection, sample_rows)
        before = copy.total_changes
        start = clock()
        results.append(write(copy))
        seconds.append(clock() - start)
        changed = copy.total_changes - before
        copy.close()
    return RolledBackCost(results[0], tuple(seconds), changed)
