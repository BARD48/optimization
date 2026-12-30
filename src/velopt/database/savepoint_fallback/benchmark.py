"""Orders are written, then a bulk insert of labels fails on a repeated one."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.savepoint_fallback import baseline, optimized

LABELS = [f"label {n % 90}" for n in range(100)]


class Work(NamedTuple):
    connection: sqlite3.Connection
    orders: list[tuple[int, str]]


class Done(NamedTuple):
    rows: list[Any]
    written: int


def _open(count: int) -> Work:
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, name TEXT)")
    connection.execute("CREATE TABLE labels (name TEXT PRIMARY KEY)")
    return Work(connection, [(n, f"order {n}") for n in range(count)])


def fast(connection: sqlite3.Connection) -> str:
    connection.executemany("INSERT INTO labels VALUES (?)", ((label,) for label in LABELS))
    return "bulk"


def slow(connection: sqlite3.Connection) -> str:
    for label in LABELS:
        connection.execute("INSERT INTO labels VALUES (?) ON CONFLICT DO NOTHING", (label,))
    return "one by one"


def _retry(connection: sqlite3.Connection, earlier: Callable[[sqlite3.Connection], object]) -> None:
    baseline.with_retry(connection, earlier, fast, slow, on=sqlite3.IntegrityError)


def _savepoint(
    connection: sqlite3.Connection, earlier: Callable[[sqlite3.Connection], object]
) -> None:
    connection.execute("BEGIN")
    earlier(connection)
    optimized.with_fallback(connection, fast, slow, on=sqlite3.IntegrityError)
    connection.execute("COMMIT")


def _run(transaction: Callable[..., None]) -> Callable[[Work], Done]:
    def run(work: Work) -> Done:
        connection, orders = work
        for table in ("orders", "labels"):
            connection.execute(f"DELETE FROM {table}")
        before = connection.total_changes
        transaction(connection, lambda c: c.executemany("INSERT INTO orders VALUES (?, ?)", orders))
        written = connection.total_changes - before
        rows = connection.execute(
            "SELECT id, name FROM orders UNION ALL SELECT 0, name FROM labels ORDER BY 1, 2"
        )
        return Done(rows.fetchall(), written)

    return run


def _close(work: Work) -> None:
    work.connection.close()


SUITE = Suite(
    technique="database.savepoint_fallback",
    variants=(
        Variant("repeat everything", _run(_retry), setup=_open, teardown=_close),
        Variant("savepoint", _run(_savepoint), setup=_open, teardown=_close),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 20_000, "large": lambda: 100_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda done: {"rows_written": done.written},
    notes="the fast step fails in every run; when it succeeds, both ways are alike",
)
