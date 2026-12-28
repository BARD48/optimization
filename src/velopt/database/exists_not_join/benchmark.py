"""Customers with at least one paid order, when most customers have many."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.exists_not_join import baseline, optimized

ORDERS_EACH = 40


class Found(NamedTuple):
    rows: list[Any]
    steps: int


def open_shop(customers: int) -> sqlite3.Connection:
    pick = random.Random(customers)
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, note TEXT)")
    connection.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer INTEGER, state TEXT, amount REAL)"
    )
    connection.executemany(
        "INSERT INTO customers VALUES (?, ?, ?)",
        ((n, f"customer {n}", f"note {n} " * 20) for n in range(customers)),
    )
    connection.executemany(
        "INSERT INTO orders (customer, state, amount) VALUES (?, ?, ?)",
        (
            (pick.randrange(customers), pick.choice(["paid", "paid", "new"]), pick.random())
            for _ in range(customers * ORDERS_EACH)
        ),
    )
    connection.execute("CREATE INDEX orders_customer ON orders (customer, state)")
    connection.commit()
    return connection


def find(function: Callable[..., list[Any]], connection: sqlite3.Connection) -> Found:
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    connection.set_progress_handler(tick, 1000)
    rows = function(
        connection,
        "customers",
        "orders",
        key="id",
        foreign_key="customer",
        columns=("name", "note"),
        child_where="state = :state",
        parameters={"state": "paid"},
    )
    connection.set_progress_handler(None, 0)
    return Found(rows, ticks * 1000)


SUITE = Suite(
    technique="database.exists_not_join",
    variants=(
        Variant(
            "join, distinct",
            lambda connection: find(baseline.parents_with_child, connection),
            setup=open_shop,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "exists",
            lambda connection: find(optimized.parents_with_child, connection),
            setup=open_shop,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 1_500, "large": lambda: 6_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"vm_steps": found.steps},
    notes="vm_steps: instructions of SQLite's virtual machine, counted in thousands",
)
