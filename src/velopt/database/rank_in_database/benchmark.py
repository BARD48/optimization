"""The three best passages of each document."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.database.rank_in_database import baseline, optimized

EACH = 50


def open_passages(documents: int) -> sqlite3.Connection:
    pick = random.Random(documents)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE passages (id INTEGER PRIMARY KEY, document INTEGER, score REAL, body TEXT)"
    )
    body = text(150)
    connection.executemany(
        "INSERT INTO passages (document, score, body) VALUES (?, ?, ?)",
        ((n % documents, round(pick.random(), 2), f"{n} {body}") for n in range(documents * EACH)),
    )
    connection.execute("CREATE INDEX passages_rank ON passages (document, score DESC, id)")
    connection.commit()
    return connection


def best(function: Callable[..., Any]) -> Callable[[sqlite3.Connection], Any]:
    return lambda connection: function(
        connection,
        "passages",
        group="document",
        order_by="score",
        key="id",
        columns=("id", "score", "body"),
        limit=3,
    )


SUITE = Suite(
    technique="database.rank_in_database",
    variants=(
        Variant(
            "rank in Python",
            best(baseline.top_per_group),
            setup=open_passages,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "rank in SQL",
            best(optimized.top_per_group),
            setup=open_passages,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 300, "large": lambda: 1_500},
    notes=f"{EACH} candidates for each document; Python receives all of them or the winners",
)
