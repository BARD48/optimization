"""Documents with twenty versions each: the current ones, some successors, and a few writes."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.precompute_on_write import baseline, optimized

VERSIONS = 20


class Prepared(NamedTuple):
    connection: sqlite3.Connection
    versions: Any


class Answer(NamedTuple):
    rows: list[Any]
    newer: list[Any]
    steps: int


def _open(make: Callable[..., Any]) -> Callable[[int], Prepared]:
    def setup(documents: int) -> Prepared:
        connection = sqlite3.connect(":memory:")
        connection.execute(
            "CREATE TABLE documents "
            "(id INTEGER PRIMARY KEY, title TEXT, version INTEGER, summary TEXT)"
        )
        connection.executemany(
            "INSERT INTO documents (title, version, summary) VALUES (?, ?, ?)",
            (
                (f"document {n % documents}", n // documents, f"summary {n} " * 20)
                for n in range(documents * VERSIONS)
            ),
        )
        connection.commit()
        versions = make(connection, "documents", key="id", series="title", version="version")
        versions.install()
        return Prepared(connection, versions)

    return setup


def run(prepared: Prepared) -> Answer:
    """Write ten new versions, read, and undo it for the next run."""
    connection, versions = prepared
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    connection.execute("BEGIN")
    connection.set_progress_handler(tick, 100)
    connection.executemany(
        "INSERT INTO documents (title, version, summary) VALUES (?, ?, 'new')",
        ((f"document {n}", VERSIONS) for n in range(10)),
    )
    rows = versions.current(("id", "title", "version"))
    newer = [versions.newer(key) for key in range(1, 101)]
    connection.set_progress_handler(None, 0)
    connection.rollback()
    return Answer(rows, newer, ticks * 100)


def _close(prepared: Prepared) -> None:
    prepared.connection.close()


SUITE = Suite(
    technique="database.precompute_on_write",
    variants=(
        Variant("join per query", run, setup=_open(baseline.VersionQuery), teardown=_close),
        Variant("links by triggers", run, setup=_open(optimized.VersionLinks), teardown=_close),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 2_000, "large": lambda: 8_000},
    equivalent=lambda a, b: a[:2] == b[:2],
    observe=lambda answer: {"vm_steps": answer.steps},
    notes="ten writes, one list of all current versions, a hundred single questions",
)
