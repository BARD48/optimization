"""One query for rare rows: without an index, with a full one, with a partial one."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.partial_index import optimized
from velopt.database.partial_index.baseline import rare_rows

CONDITION = "state = 'failed'"
COLUMNS = ("created", "id")


class Prepared(NamedTuple):
    connection: sqlite3.Connection
    index_pages: int


class Found(NamedTuple):
    rows: list[Any]
    index_pages: int


def _nothing(connection: sqlite3.Connection) -> None:
    connection.execute("SELECT 1").close()


def _full(connection: sqlite3.Connection) -> None:
    connection.execute("CREATE INDEX jobs_state ON jobs (state, created, id)")


def _partial(connection: sqlite3.Connection) -> None:
    optimized.ensure_partial_index(connection, "jobs", COLUMNS, CONDITION)


def _open(add_index: Callable[[sqlite3.Connection], None]) -> Callable[[int], Prepared]:
    def pages(connection: sqlite3.Connection) -> int:
        return int(connection.execute("PRAGMA page_count").fetchone()[0])

    def setup(count: int) -> Prepared:
        pick = random.Random(count)
        connection = sqlite3.connect(":memory:")
        connection.execute(
            "CREATE TABLE jobs (id INTEGER PRIMARY KEY, created INTEGER, state TEXT, payload TEXT)"
        )
        connection.executemany(
            "INSERT INTO jobs (created, state, payload) VALUES (?, ?, ?)",
            (
                (pick.randrange(count), "failed" if pick.random() < 0.004 else "done", "x" * 900)
                for _ in range(count)
            ),
        )
        connection.commit()
        before = pages(connection)
        add_index(connection)
        return Prepared(connection, pages(connection) - before)

    return setup


def _run(prepared: Prepared) -> Found:
    return Found(rare_rows(prepared.connection, "jobs", COLUMNS, CONDITION), prepared.index_pages)


def _close(prepared: Prepared) -> None:
    prepared.connection.close()


SUITE = Suite(
    technique="database.partial_index",
    variants=(
        Variant("no index", _run, setup=_open(_nothing), teardown=_close),
        Variant("full index", _run, setup=_open(_full), teardown=_close),
        Variant("partial index", _run, setup=_open(_partial), teardown=_close),
    ),
    datasets={"small": lambda: 4_000, "medium": lambda: 20_000, "large": lambda: 60_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"index_pages": found.index_pages, "rows": len(found.rows)},
    notes="the query is the same in all variants; building the index is not timed",
)
