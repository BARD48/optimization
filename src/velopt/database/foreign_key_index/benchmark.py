"""Delete parents without children, with and without an index on the reference."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.foreign_key_index import optimized
from velopt.database.foreign_key_index.baseline import delete_parents

DELETED = 20


class Deleted(NamedTuple):
    rows: int
    left: tuple[int, int]
    steps: int


def open_shop(orders: int) -> sqlite3.Connection:
    """Orders refer to customers 1 to 100; the twenty customers after that have none."""
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    connection.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, note TEXT, "
        "customer INTEGER REFERENCES customers (id))"
    )
    connection.executemany(
        "INSERT INTO customers VALUES (?, ?)", ((n, f"customer {n}") for n in range(1, 121))
    )
    connection.executemany(
        "INSERT INTO orders (note, customer) VALUES (?, ?)",
        (("note " * 20, n * 7 % 100 + 1) for n in range(orders)),
    )
    connection.commit()
    return connection


def _open_indexed(orders: int) -> sqlite3.Connection:
    connection = open_shop(orders)
    optimized.ensure_reference_indexes(connection)
    return connection


def run(connection: sqlite3.Connection) -> Deleted:
    """Delete, look at what is left, and take it back, so that the next run finds the same."""
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    connection.execute("BEGIN")
    connection.set_progress_handler(tick, 100)
    rows = delete_parents(connection, "customers", "id", range(101, 101 + DELETED))
    connection.set_progress_handler(None, 0)
    left = connection.execute(
        "SELECT (SELECT count(*) FROM customers), (SELECT count(*) FROM orders)"
    ).fetchone()
    connection.rollback()
    return Deleted(rows, left, ticks * 100)


_close: Callable[[sqlite3.Connection], None] = sqlite3.Connection.close

SUITE = Suite(
    technique="database.foreign_key_index",
    variants=(
        Variant("no index", run, setup=open_shop, teardown=_close),
        Variant("index on reference", run, setup=_open_indexed, teardown=_close),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 20_000, "large": lambda: 100_000},
    equivalent=lambda a, b: a[:2] == b[:2],
    observe=lambda deleted: {"vm_steps": deleted.steps},
    notes=f"{DELETED} parents deleted one by one; vm_steps in hundreds",
)
