"""Accounts of which one in a hundred is not active: some writes, then the question for those."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.inverse_marker import baseline, optimized


class Prepared(NamedTuple):
    connection: sqlite3.Connection
    flag: Any
    index_pages: int


class Answer(NamedTuple):
    rows: list[Any]
    index_pages: int


def _open(make: Callable[..., Any]) -> Callable[[int], Prepared]:
    def pages(connection: sqlite3.Connection) -> int:
        return int(connection.execute("PRAGMA page_count").fetchone()[0])

    def setup(count: int) -> Prepared:
        connection = sqlite3.connect(":memory:")
        connection.execute(
            "CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, active INTEGER)"
        )
        connection.executemany(
            "INSERT INTO accounts (name, active) VALUES (?, ?)",
            ((f"account {n}", int(n % 100 != 0)) for n in range(count)),
        )
        connection.commit()
        before = pages(connection)
        flag = make(connection, "accounts", "id", "active")
        flag.install()
        return Prepared(connection, flag, pages(connection) - before)

    return setup


def run(prepared: Prepared) -> Answer:
    """New accounts, some closed and some opened again, then the list; undone for the next run."""
    connection, flag, index_pages = prepared
    connection.execute("BEGIN")
    connection.executemany(
        "INSERT INTO accounts (name, active) VALUES (?, ?)",
        ((f"new {n}", int(n % 100 != 0)) for n in range(500)),
    )
    connection.execute("UPDATE accounts SET active = 0 WHERE id % 97 = 0 AND id < 2000")
    connection.execute("UPDATE accounts SET active = 1 WHERE id % 101 = 0 AND id < 2000")
    rows = flag.rare(("id", "name"))
    connection.rollback()
    return Answer(rows, index_pages)


def _close(prepared: Prepared) -> None:
    prepared.connection.close()


SUITE = Suite(
    technique="database.inverse_marker",
    variants=(
        Variant("index on flag", run, setup=_open(baseline.IndexedFlag), teardown=_close),
        Variant("minority marked", run, setup=_open(optimized.MinorityFlag), teardown=_close),
    ),
    datasets={"small": lambda: 10_000, "medium": lambda: 100_000, "large": lambda: 400_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda answer: {"index_pages": answer.index_pages},
    time_is_secondary=True,
    notes="index_pages: what the index and the marker add to the database",
)
