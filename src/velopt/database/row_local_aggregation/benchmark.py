"""The sum of twenty numbers in each row, delivered with three other columns of the row."""

from __future__ import annotations

import json
import random
import sqlite3
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database.row_local_aggregation import baseline, optimized

COLUMNS = ("code", "customer", "note")


def _open(count: int) -> sqlite3.Connection:
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE purchase (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,"
        " customer TEXT, note TEXT, prices TEXT)"
    )
    connection.executemany(
        "INSERT INTO purchase (code, customer, note, prices) VALUES (?, ?, ?, ?)",
        (
            (
                f"{pick.getrandbits(64):016x}",
                f"customer {pick.randrange(50)}",
                "x" * 120,
                json.dumps([pick.randrange(1000) for _ in range(20)]) if number % 50 else None,
            )
            for number in range(count)
        ),
    )
    connection.commit()
    return connection


def _run(add: Callable[..., list[tuple[Any, ...]]]) -> Callable[[sqlite3.Connection], Any]:
    return lambda connection: add(connection, "purchase", COLUMNS, "prices")


SUITE = Suite(
    technique="database.row_local_aggregation",
    variants=(
        Variant("join and group", _run(baseline.sum_by_grouping), _open, sqlite3.Connection.close),
        Variant("fold in the row", _run(optimized.sum_in_row), _open, sqlite3.Connection.close),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 2_000, "large": lambda: 8_000},
    equivalent=lambda a, b: sorted(a) == sorted(b),
)
