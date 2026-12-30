"""New values for a part of a table. SQLite answers in the process, so no round trip is saved."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.bulk_update import baseline, optimized


class State(NamedTuple):
    connection: sqlite3.Connection
    rows: list[tuple[Any, ...]]


class Result(NamedTuple):
    updated: int
    missing: list[Any]
    table: list[tuple[Any, ...]]
    statements: int


def rows(count: int) -> list[tuple[Any, ...]]:
    pick = random.Random(count)
    keys = pick.sample(range(count * 4 + count // 50), count)
    return [(key, pick.randrange(1000), pick.random(), f"note {key}") for key in keys]


def _setup(data: list[tuple[Any, ...]]) -> State:
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE item (id INTEGER PRIMARY KEY, amount INTEGER, score REAL, note TEXT)"
    )
    connection.executemany(
        "INSERT INTO item VALUES (?, 0, 0, '')", ((n,) for n in range(len(data) * 4))
    )
    connection.commit()
    return State(connection, data)


def _run(update: Callable[..., optimized.Updated]) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        done = update(state.connection, "item", "id", ("amount", "score", "note"), state.rows)
        checks = state.connection.execute(
            "SELECT count(*), sum(amount), sum(score), sum(length(note)) FROM item"
        ).fetchall()
        return Result(done.updated, done.missing, checks, done.statements)

    return run


SUITE = Suite(
    technique="database.bulk_update",
    variants=(
        Variant("one by one", _run(baseline.update_each), _setup, lambda s: s.connection.close()),
        Variant("joined list", _run(optimized.update_many), _setup, lambda s: s.connection.close()),
    ),
    datasets={
        "small": lambda: rows(500),
        "medium": lambda: rows(5_000),
        "large": lambda: rows(30_000),
    },
    equivalent=lambda a, b: a[:3] == b[:3],
    observe=lambda result: {"statements": result.statements},
    time_is_secondary=True,
    notes="with a database server, every statement is a round trip on top of the time shown here",
)
