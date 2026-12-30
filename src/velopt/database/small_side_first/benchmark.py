"""Orders with a complaint: a few complaints, many orders."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.small_side_first import baseline, optimized


class Found(NamedTuple):
    rows: list[Any]
    steps: int


def open_shop(orders: int, complaints: int = 60) -> sqlite3.Connection:
    pick = random.Random(orders)
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, name TEXT, note TEXT)")
    connection.execute(
        "CREATE TABLE complaints (id INTEGER PRIMARY KEY, parent INTEGER, body TEXT)"
    )
    connection.executemany(
        "INSERT INTO orders VALUES (?, ?, ?)",
        ((n, f"order {n}", "note " * 40) for n in range(orders)),
    )
    connection.executemany(
        "INSERT INTO complaints (parent, body) VALUES (?, ?)",
        ((pick.randrange(orders), "text " * 20) for _ in range(complaints)),
    )
    connection.execute("CREATE INDEX complaints_parent ON complaints (parent)")
    connection.commit()
    return connection


def find(function: Callable[..., list[Any]], connection: sqlite3.Connection) -> Found:
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    connection.set_progress_handler(tick, 100)
    rows = function(
        connection, "orders", "complaints", key="id", foreign_key="parent", columns=("name", "note")
    )
    connection.set_progress_handler(None, 0)
    return Found(rows, ticks * 100)


SUITE = Suite(
    technique="database.small_side_first",
    variants=(
        Variant(
            "ask every parent",
            lambda connection: find(baseline.parents_of_rare_children, connection),
            setup=open_shop,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "start from children",
            lambda connection: find(optimized.parents_of_rare_children, connection),
            setup=open_shop,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 4_000, "medium": lambda: 30_000, "large": lambda: 150_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"vm_steps": found.steps},
    notes="sixty complaints in every data set; vm_steps in hundreds",
)
