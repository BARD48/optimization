"""A nightly import that repeats what is stored, except for one row in twenty."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.skip_noop_update import baseline, optimized

COLUMNS = ("name", "price", "state")


class Import(NamedTuple):
    connection: sqlite3.Connection
    rows: list[tuple[Any, ...]]


class Imported(NamedTuple):
    table: list[tuple[Any, ...]]
    written: int


def open_import(count: int) -> Import:
    """Articles with three indexes, and the same articles again with a few changes."""
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE articles "
        "(id INTEGER PRIMARY KEY, name TEXT, price REAL, state TEXT, body TEXT)"
    )
    rows: list[tuple[Any, ...]] = [
        (n, f"article {pick.randrange(count)}", pick.random(), pick.choice(["on", "off", None]))
        for n in range(count)
    ]
    connection.executemany(
        "INSERT INTO articles VALUES (?, ?, ?, ?, ?)", ((*row, "text " * 60) for row in rows)
    )
    for column in COLUMNS:
        connection.execute(f"CREATE INDEX articles_{column} ON articles ({column}, id)")
    connection.commit()
    incoming = [
        (key, name, price + 1, state) if pick.random() < 0.05 else (key, name, price, state)
        for key, name, price, state in rows
    ]
    return Import(connection, incoming)


def _run(update: Callable[..., int]) -> Callable[[Import], Imported]:
    def run(work: Import) -> Imported:
        """Update, read the narrow columns back, and undo it for the next run."""
        work.connection.execute("BEGIN")
        written = update(work.connection, "articles", "id", COLUMNS, work.rows)
        table = work.connection.execute("SELECT id, name, price, state FROM articles").fetchall()
        work.connection.rollback()
        return Imported(table, written)

    return run


def _close(work: Import) -> None:
    work.connection.close()


SUITE = Suite(
    technique="database.skip_noop_update",
    variants=(
        Variant("write all", _run(baseline.update_changed), setup=open_import, teardown=_close),
        Variant(
            "write changes", _run(optimized.update_changed), setup=open_import, teardown=_close
        ),
    ),
    datasets={"small": lambda: 500, "medium": lambda: 4_000, "large": lambda: 16_000},
    equivalent=lambda a, b: a.table == b.table,
    observe=lambda imported: {"rows_written": imported.written},
    notes="reading the table back and rolling back are part of both times",
)
