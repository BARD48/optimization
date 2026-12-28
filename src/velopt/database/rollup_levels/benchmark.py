"""Small changes to a table, each followed by the total. Every run is rolled back."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.rollup_levels import baseline, optimized

ROLLUP = optimized.Rollup("item", "parent", "amount", "parent_sum")
CHANGES = 10


class Data(NamedTuple):
    items: int
    parents: int


class Totals(NamedTuple):
    totals: list[tuple[int, int | float]]
    steps: int


def _open(data: Data) -> sqlite3.Connection:
    pick = random.Random(data.items)
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, parent INTEGER, amount INTEGER)")
    connection.executemany(
        "INSERT INTO item VALUES (?, ?, ?)",
        ((n, pick.randrange(data.parents), pick.randrange(1000)) for n in range(data.items)),
    )
    connection.commit()
    optimized.create_rollup(connection, ROLLUP)
    return connection


def _run(levels: bool) -> Callable[[sqlite3.Connection], Totals]:
    def run(connection: sqlite3.Connection) -> Totals:
        ticks = 0

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        totals = []
        connection.set_progress_handler(tick, 100)
        connection.execute("BEGIN")
        for change in range(CHANGES):
            target = (change * 7919) % 1000
            (old,) = connection.execute(
                "SELECT parent FROM item WHERE id = ?", (target,)
            ).fetchone()
            connection.execute(
                "UPDATE item SET parent = ?, amount = ? WHERE id = ?", (change, change, target)
            )
            if levels:
                optimized.touch_parents(connection, ROLLUP, (old, change))
                totals.append(optimized.rollup_total(connection, ROLLUP))
            else:
                totals.append(baseline.full_total(connection, ROLLUP))
        connection.execute("ROLLBACK")
        connection.set_progress_handler(None, 0)
        return Totals(totals, ticks * 100)

    return run


SUITE = Suite(
    technique="database.rollup_levels",
    variants=(
        Variant("full recount", _run(False), _open, sqlite3.Connection.close),
        Variant("touched parents", _run(True), _open, sqlite3.Connection.close),
    ),
    datasets={
        "small": lambda: Data(5_000, 50),
        "medium": lambda: Data(50_000, 300),
        "large": lambda: Data(300_000, 1_000),
    },
    equivalent=lambda a, b: a.totals == b.totals,
    observe=lambda result: {"vm_steps": result.steps},
    notes=f"{CHANGES} changes that move an item, each followed by the total; vm_steps: instructions"
    " of SQLite's virtual machine, which grow with the rows read",
)
