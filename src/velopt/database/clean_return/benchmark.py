"""Many short uses of one pool; some users leave a mess, the next ones look what they got."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.clean_return import baseline, optimized


class Uses(NamedTuple):
    answers: list[int]
    surprises: int
    discarded: int


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("PRAGMA foreign_keys = 1")
    connection.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, n INTEGER)")
    connection.executemany("INSERT INTO item (n) VALUES (?)", ((n,) for n in range(200)))
    connection.commit()
    return connection


def _leave_transaction(connection: sqlite3.Connection) -> None:
    connection.execute("DELETE FROM item WHERE id < 100")


def _leave_factory(connection: sqlite3.Connection) -> None:
    connection.row_factory = sqlite3.Row


def _leave_setting(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA foreign_keys = 0")


def _leave_table(connection: sqlite3.Connection) -> None:
    connection.execute("CREATE TEMP TABLE IF NOT EXISTS item AS SELECT 1 AS id, 2 AS n")


MESS = (_leave_factory, _leave_setting, _leave_transaction, _leave_table)


def _surprises(connection: sqlite3.Connection) -> int:
    (enforced,) = connection.execute("PRAGMA foreign_keys").fetchone()
    (count,) = row = connection.execute("SELECT count(*) FROM item").fetchone()
    return (type(row) is not tuple) + (enforced != 1) + connection.in_transaction + (count != 200)


def _run(pool_type: Callable[..., Any]) -> Callable[[int], Uses]:
    def run(uses: int) -> Uses:
        pool = pool_type(connect, 1)
        try:
            answers = []
            for number in range(uses):
                with pool.connection() as connection:
                    query = "SELECT sum(n) FROM item WHERE id % 7 = ?"
                    answers.append(connection.execute(query, (number % 7,)).fetchone()[0])
            surprises = 0
            for leave in MESS:
                with pool.connection() as connection:
                    leave(connection)
                with pool.connection() as connection:
                    surprises += _surprises(connection)
            return Uses(answers, surprises, pool.discarded)
        finally:
            pool.close()

    return run


SUITE = Suite(
    technique="database.clean_return",
    variants=(
        Variant("trust", _run(baseline.TrustingPool)),
        Variant("proven clean", _run(optimized.CleanPool)),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1_000, "large": lambda: 3_000},
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda uses: {"surprises": uses.surprises, "discarded": uses.discarded},
    time_is_secondary=True,
    notes="surprises: things a user found that an earlier user had left; the check costs time",
)
