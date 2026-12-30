"""The first hundred matches of a filter that many rows meet."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.limit_plus_one import baseline, optimized

CAP = 100
QUERY = "SELECT id, name FROM entries WHERE amount >= :low ORDER BY id"


class Fetched(NamedTuple):
    result: optimized.Capped
    steps: int


def open_entries(count: int) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, name TEXT, amount INTEGER)")
    connection.executemany(
        "INSERT INTO entries (name, amount) VALUES (?, ?)",
        ((f"entry {n}", n * 7919 % 1000) for n in range(count)),
    )
    connection.commit()
    return connection


def _run(
    fetch: Callable[..., optimized.Capped],
) -> Callable[[sqlite3.Connection], Fetched]:
    def run(connection: sqlite3.Connection) -> Fetched:
        ticks = 0

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        connection.set_progress_handler(tick, 100)
        result = fetch(connection, QUERY, {"low": 500}, cap=CAP)
        connection.set_progress_handler(None, 0)
        return Fetched(result, ticks * 100)

    return run


SUITE = Suite(
    technique="database.limit_plus_one",
    variants=(
        Variant(
            "count, then fetch",
            _run(baseline.fetch_capped),
            setup=open_entries,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "one row more",
            _run(optimized.fetch_capped),
            setup=open_entries,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 20_000, "medium": lambda: 150_000, "large": lambda: 600_000},
    equivalent=lambda a, b: a.result == b.result,
    observe=lambda fetched: {"vm_steps": fetched.steps},
    notes="half of the rows match; vm_steps in hundreds",
)
