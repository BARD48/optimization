"""The twenty newest open messages with their bodies, out of a table without a fitting index."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.choose_then_open import baseline, optimized


class Newest(NamedTuple):
    rows: list[Any]
    steps: int


def open_mailbox(count: int) -> sqlite3.Connection:
    """Messages with a preview; most of them have a long body in a table of its own."""
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE messages (id INTEGER PRIMARY KEY, sent INTEGER, state TEXT, preview TEXT)"
    )
    connection.execute("CREATE TABLE bodies (message INTEGER PRIMARY KEY, body TEXT)")
    connection.executemany(
        "INSERT INTO messages VALUES (?, ?, ?, ?)",
        (
            (n, pick.randrange(count // 2 + 1), pick.choice(["open", "done"]), f"preview {n} " * 20)
            for n in range(count)
        ),
    )
    connection.executemany(
        "INSERT INTO bodies VALUES (?, ?)", ((n, f"body {n} " * 150) for n in range(count) if n % 7)
    )
    connection.commit()
    return connection


def newest(function: Callable[..., list[Any]], connection: sqlite3.Connection) -> list[Any]:
    return function(
        connection,
        "messages",
        "bodies",
        key="id",
        item_key="message",
        order_by="sent",
        columns=("id", "sent", "preview"),
        detail_columns=("body",),
        limit=20,
        where="state = :state",
        parameters={"state": "open"},
    )


def _run(function: Callable[..., list[Any]]) -> Callable[[sqlite3.Connection], Newest]:
    def run(connection: sqlite3.Connection) -> Newest:
        ticks = 0

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        connection.set_progress_handler(tick, 1000)
        rows = newest(function, connection)
        connection.set_progress_handler(None, 0)
        return Newest(rows, ticks * 1000)

    return run


SUITE = Suite(
    technique="database.choose_then_open",
    variants=(
        Variant(
            "join, then cut",
            _run(baseline.newest_with_details),
            setup=open_mailbox,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "cut, then join",
            _run(optimized.newest_with_details),
            setup=open_mailbox,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 4_000, "medium": lambda: 20_000, "large": lambda: 60_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"vm_steps": found.steps},
    notes="vm_steps: instructions of SQLite's virtual machine, counted in thousands",
)
