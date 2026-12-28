"""The last twenty messages a person sent or received."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.split_or import baseline, optimized

PEOPLE = 30


class Found(NamedTuple):
    rows: list[Any]
    steps: int


def open_mail(count: int) -> sqlite3.Connection:
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE messages (id INTEGER PRIMARY KEY, sender INTEGER, receiver INTEGER, "
        "sent INTEGER, body TEXT)"
    )
    connection.executemany(
        "INSERT INTO messages (sender, receiver, sent, body) VALUES (?, ?, ?, ?)",
        (
            (pick.randrange(PEOPLE), pick.randrange(PEOPLE), pick.randrange(count), "text " * 60)
            for _ in range(count)
        ),
    )
    connection.execute("CREATE INDEX messages_sender ON messages (sender, sent, id)")
    connection.execute("CREATE INDEX messages_receiver ON messages (receiver, sent, id)")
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
        connection,
        "messages",
        "sender",
        "receiver",
        3,
        key="id",
        order_by="sent",
        columns=("sender", "receiver", "body"),
        limit=20,
    )
    connection.set_progress_handler(None, 0)
    return Found(rows, ticks * 100)


SUITE = Suite(
    technique="database.split_or",
    variants=(
        Variant(
            "or",
            lambda connection: find(baseline.either_column, connection),
            setup=open_mail,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "two lookups merged",
            lambda connection: find(optimized.either_column, connection),
            setup=open_mail,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 8_000, "medium": lambda: 40_000, "large": lambda: 150_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"vm_steps": found.steps},
    notes="both variants have the same two indexes; vm_steps in hundreds",
)
