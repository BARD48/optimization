"""Four counts over a table of wide rows. Both variants have the same indexes at hand."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.split_counts import baseline, optimized

QUESTIONS = {
    "open": "state = 'open'",
    "late": "state = 'open' AND due < :today",
    "unassigned": "owner IS NULL",
    "all": "1 = 1",
}


class Counted(NamedTuple):
    counts: dict[str, int]
    steps: int


def _open(count: int) -> sqlite3.Connection:
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE cases (id INTEGER PRIMARY KEY, body TEXT, state TEXT, due INTEGER, owner)"
    )
    connection.executemany(
        "INSERT INTO cases (body, state, due, owner) VALUES (?, ?, ?, ?)",
        (
            (
                "x" * 900,
                "open" if pick.random() < 0.1 else "closed",
                pick.randrange(365),
                pick.randrange(1, 40) if pick.random() < 0.95 else None,
            )
            for _ in range(count)
        ),
    )
    connection.execute("CREATE INDEX cases_state ON cases (state, due)")
    connection.execute("CREATE INDEX cases_owner ON cases (owner)")
    connection.commit()
    return connection


def _run(count_each: Callable[..., dict[str, int]]) -> Callable[[sqlite3.Connection], Counted]:
    def run(connection: sqlite3.Connection) -> Counted:
        ticks = 0

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        connection.set_progress_handler(tick, 1000)
        counts = count_each(connection, "cases", QUESTIONS, {"today": 100})
        connection.set_progress_handler(None, 0)
        return Counted(counts, ticks * 1000)

    return run


SUITE = Suite(
    technique="database.split_counts",
    variants=(
        Variant(
            "one pass",
            _run(baseline.count_each),
            setup=_open,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "a count each",
            _run(optimized.count_each),
            setup=_open,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 3_000, "medium": lambda: 15_000, "large": lambda: 60_000},
    equivalent=lambda a, b: a.counts == b.counts,
    observe=lambda counted: {"vm_steps": counted.steps},
    notes="vm_steps: instructions of SQLite's virtual machine, counted in thousands",
)
