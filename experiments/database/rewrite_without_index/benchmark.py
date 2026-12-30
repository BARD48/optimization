"""Both forms of the statement, on the same table with and without the indexes."""

from __future__ import annotations

import random
import sqlite3
from typing import NamedTuple

from experiments.database.rewrite_without_index import baseline, optimized
from velopt.bench import Suite, Variant

QUESTIONS = {
    "open": "state = 'open'",
    "late": "state = 'open' AND due < :today",
    "unassigned": "owner IS NULL",
    "due today": "due = :today",
}
TODAY = {"today": 100}
INDEXES = ("state, due", "owner", "due")


class Cases(NamedTuple):
    connection: sqlite3.Connection
    count: int


class Counted(NamedTuple):
    counts: dict[str, int]
    rows_opened: int


def _table(count: int, indexes: tuple[str, ...]) -> Cases:
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE cases (id INTEGER PRIMARY KEY, body TEXT, state TEXT, due INTEGER, owner)"
    )
    connection.executemany(
        "INSERT INTO cases (body, state, due, owner) VALUES (?, ?, ?, ?)",
        (
            (
                "x" * 900,
                "open" if pick.random() < 0.1 else "closed",
                pick.randrange(365),
                pick.randrange(1, 40) if pick.random() < 0.95 else None,
            )
            for _ in range(count)
        ),
    )
    for number, columns in enumerate(indexes):
        connection.execute(f"CREATE INDEX cases_{number} ON cases ({columns})")
    connection.commit()
    return Cases(connection, count)


def _without_index(count: int) -> Cases:
    return _table(count, ())


def _with_index(count: int) -> Cases:
    return _table(count, INDEXES)


def _one_pass(cases: Cases) -> Counted:
    counts = baseline.count_each(cases.connection, "cases", QUESTIONS, TODAY)
    return Counted(counts, cases.count)


def _count_each(cases: Cases) -> Counted:
    """Asking for the plan is part of the time; it is small against any of the counts."""
    reads = optimized.whole_table_reads(cases.connection, "cases", QUESTIONS, TODAY)
    counts = optimized.count_each(cases.connection, "cases", QUESTIONS, TODAY)
    return Counted(counts, reads * cases.count)


def _close(cases: Cases) -> None:
    cases.connection.close()


SUITE = Suite(
    technique="database.rewrite_without_index",
    variants=(
        Variant("one pass", _one_pass, setup=_without_index, teardown=_close),
        Variant("a count each", _count_each, setup=_without_index, teardown=_close),
        Variant("one pass, indexes", _one_pass, setup=_with_index, teardown=_close),
        Variant("a count each, indexes", _count_each, setup=_with_index, teardown=_close),
    ),
    datasets={"small": lambda: 3_000, "medium": lambda: 15_000, "large": lambda: 60_000},
    equivalent=lambda a, b: a.counts == b.counts,
    observe=lambda counted: {"rows_opened": counted.rows_opened},
    notes="only statement and indexes together are faster; each alone gains nothing",
)
