"""The content of a table with four indexes is replaced by rows in random order."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.index_after_load import baseline, optimized

COLUMNS = ("name", "number", "team", "score")
SCHEMA = """
CREATE TABLE entry (id INTEGER PRIMARY KEY, name TEXT, number INTEGER, team TEXT, score REAL);
CREATE INDEX entry_name ON entry (name);
CREATE INDEX entry_team ON entry (team, score);
CREATE INDEX entry_low ON entry (score) WHERE score < 0.5;
CREATE UNIQUE INDEX entry_number ON entry (number);
"""


class State(NamedTuple):
    connection: sqlite3.Connection
    rows: list[tuple[Any, ...]]


def rows(count: int) -> list[tuple[Any, ...]]:
    pick = random.Random(count)
    numbers = pick.sample(range(count * 20), count)
    return [
        (f"name {pick.random()}", number, f"team {pick.randrange(50)}", pick.random())
        for number in numbers
    ]


def _setup(data: list[tuple[Any, ...]]) -> State:
    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA)
    return State(connection, data)


def _run(load: Callable[..., int]) -> Callable[[State], Any]:
    def run(state: State) -> Any:
        connection = state.connection
        count = load(connection, "entry", COLUMNS, state.rows, replace=True)
        checks = connection.execute(
            "SELECT count(*), sum(number), min(name), max(name), sum(score) FROM entry"
        ).fetchone()
        indexes = connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'index' ORDER BY name"
        ).fetchall()
        return count, checks, indexes

    return run


SUITE = Suite(
    technique="database.index_after_load",
    variants=(
        Variant("indexes in place", _run(baseline.load), _setup, lambda s: s.connection.close()),
        Variant(
            "load, then index",
            _run(optimized.load_then_index),
            _setup,
            lambda s: s.connection.close(),
        ),
    ),
    datasets={
        "small": lambda: rows(2_000),
        "medium": lambda: rows(10_000),
        "large": lambda: rows(30_000),
    },
    notes="both refresh the planner's statistics; a checksum of the table is part of every run",
)
