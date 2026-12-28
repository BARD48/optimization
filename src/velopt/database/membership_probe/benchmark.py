"""Ten hits for a reader who may see three quarters of all documents."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.membership_probe import baseline, optimized

READER = 3


class Search(NamedTuple):
    connection: sqlite3.Connection
    ranking: list[int]


class Found(NamedTuple):
    keys: list[int]
    steps: int


def open_search(documents: int, share: float = 0.75) -> Search:
    """``share`` of the documents is granted to the reader; the ranking has two hundred of all."""
    pick = random.Random(documents)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE grants (reader INTEGER, item INTEGER, PRIMARY KEY (reader, item)) "
        "WITHOUT ROWID"
    )
    connection.executemany(
        "INSERT INTO grants VALUES (?, ?)",
        ((READER, item) for item in range(documents) if pick.random() < share),
    )
    connection.commit()
    return Search(connection, pick.sample(range(documents), min(200, documents)))


def find(function: Callable[..., list[Any]], search: Search) -> Found:
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    search.connection.set_progress_handler(tick, 10)
    keys = function(
        search.connection,
        iter(search.ranking),
        "grants",
        reader_column="reader",
        item_column="item",
        reader=READER,
        limit=10,
    )
    search.connection.set_progress_handler(None, 0)
    return Found(keys, ticks * 10)


def _close(search: Search) -> None:
    search.connection.close()


SUITE = Suite(
    technique="database.membership_probe",
    variants=(
        Variant(
            "load all rights",
            lambda search: find(baseline.visible_top, search),
            setup=open_search,
            teardown=_close,
        ),
        Variant(
            "ask per candidate",
            lambda search: find(optimized.visible_top, search),
            setup=open_search,
            teardown=_close,
        ),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 50_000, "large": lambda: 400_000},
    equivalent=lambda a, b: a.keys == b.keys,
    observe=lambda found: {"vm_steps": found.steps},
    notes="the reader may see three quarters of the documents; vm_steps in tens",
)
