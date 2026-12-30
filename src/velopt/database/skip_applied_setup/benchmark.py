"""Many starts of a program on a database file that is set up already."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.skip_applied_setup import baseline, optimized

STARTS = 5


class State(NamedTuple):
    folder: tempfile.TemporaryDirectory[str]
    connection: sqlite3.Connection
    statements: list[str]


class Started(NamedTuple):
    objects: list[tuple[str, str]]
    write_locks: int
    statements: int


def setup_of(tables: int) -> list[str]:
    statements = []
    for number in range(tables):
        name = f"t{number}"
        columns = ", ".join(f"c{n} TEXT NOT NULL DEFAULT ''" for n in range(8))
        statements += [
            f"CREATE TABLE IF NOT EXISTS {name} (id INTEGER PRIMARY KEY, {columns})",
            f"CREATE INDEX IF NOT EXISTS {name}_c0 ON {name} (c0)",
            f"CREATE INDEX IF NOT EXISTS {name}_c1 ON {name} (c1, c2) WHERE c3 <> ''",
            f"INSERT OR IGNORE INTO {name} (id, c0) VALUES (1, 'the default row')",
        ]
    return statements


def _open(tables: int) -> State:
    folder = tempfile.TemporaryDirectory()
    connection = sqlite3.connect(Path(folder.name) / "app.db")
    connection.execute("PRAGMA journal_mode = WAL")
    statements = setup_of(tables)
    optimized.ensure_schema(connection, statements)
    return State(folder, connection, statements)


def _close(state: State) -> None:
    state.connection.close()
    state.folder.cleanup()


def _run(start: Callable[..., optimized.Applied]) -> Callable[[State], Started]:
    def run(state: State) -> Started:
        connection, locks = state.connection, 0

        def watch(statement: str) -> None:
            nonlocal locks
            locks += statement == "BEGIN IMMEDIATE"

        ran = 0
        connection.set_trace_callback(watch)
        for _ in range(STARTS):
            ran += start(connection, state.statements).statements
        connection.set_trace_callback(None)
        objects = connection.execute(
            "SELECT type, name FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"
        ).fetchall()
        return Started(objects, locks, ran)

    return run


SUITE = Suite(
    technique="database.skip_applied_setup",
    variants=(
        Variant("run all again", _run(baseline.apply_all), _open, _close),
        Variant("compare first", _run(optimized.ensure_schema), _open, _close),
    ),
    datasets={"small": lambda: 5, "medium": lambda: 25, "large": lambda: 100},
    equivalent=lambda a, b: a.objects == b.objects,
    observe=lambda started: {
        "write_locks": started.write_locks,
        "statements": started.statements,
    },
    time_is_secondary=True,
    notes=f"{STARTS} starts on a database that is set up already, with no other writer to wait for",
)
