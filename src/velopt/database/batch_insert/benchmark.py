"""Load an empty table in a file database: a commit per row against one for all."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.database.batch_insert import baseline, optimized

COLUMNS = ("id", "name", "score", "note")


class Load(NamedTuple):
    connection: sqlite3.Connection
    folder: tempfile.TemporaryDirectory[str]
    rows: list[tuple[Any, ...]]


class Loaded(NamedTuple):
    rows: list[tuple[Any, ...]]
    commits: int


def _rows(count: int) -> list[tuple[Any, ...]]:
    return [tuple(record[column] for column in COLUMNS) for record in records(count)]


def _open(rows: list[tuple[Any, ...]]) -> Load:
    folder = tempfile.TemporaryDirectory()
    connection = sqlite3.connect(Path(folder.name) / "load.db")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute(
        "CREATE TABLE entries (id INTEGER PRIMARY KEY, name TEXT, score REAL, note TEXT)"
    )
    return Load(connection, folder, rows)


def _close(load: Load) -> None:
    load.connection.close()
    load.folder.cleanup()


def _run(insert: Callable[..., int]) -> Callable[[Load], Loaded]:
    def run(load: Load) -> Loaded:
        commits = 0

        def seen(statement: str) -> None:
            nonlocal commits
            commits += statement == "COMMIT"

        connection = load.connection
        connection.execute("DELETE FROM entries")
        connection.commit()
        connection.set_trace_callback(seen)
        insert(connection, "entries", COLUMNS, iter(load.rows))
        connection.set_trace_callback(None)
        rows = connection.execute("SELECT id, name, score, note FROM entries ORDER BY id")
        return Loaded(rows.fetchall(), commits)

    return run


SUITE = Suite(
    technique="database.batch_insert",
    variants=(
        Variant("commit per row", _run(baseline.insert_many), setup=_open, teardown=_close),
        Variant("one transaction", _run(optimized.insert_many), setup=_open, teardown=_close),
    ),
    datasets={
        "small": lambda: _rows(200),
        "medium": lambda: _rows(1_500),
        "large": lambda: _rows(6_000),
    },
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda loaded: {"commits": loaded.commits},
    notes="file database, WAL, synchronous = NORMAL; emptying and reading back are included",
)
