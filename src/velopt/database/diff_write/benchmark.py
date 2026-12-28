"""Save an edited list, then the old one again: one line in fifty differs, one goes, one comes."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.database.diff_write import baseline, optimized

COLUMNS = ("code", "name", "note")
Rows = list[tuple[Any, ...]]


class Work(NamedTuple):
    connection: sqlite3.Connection
    folder: tempfile.TemporaryDirectory[str]
    old: Rows
    edited: Rows


class Saved(NamedTuple):
    table: Rows
    written: int


def _open(count: int) -> Work:
    folder = tempfile.TemporaryDirectory()
    connection = sqlite3.connect(Path(folder.name) / "lists.db")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute(
        "CREATE TABLE lines (id INTEGER PRIMARY KEY, list INTEGER, code TEXT, name TEXT, "
        "note TEXT, place INTEGER)"
    )
    connection.execute("CREATE UNIQUE INDEX lines_code ON lines (list, code)")
    connection.execute("CREATE INDEX lines_name ON lines (name)")
    connection.execute("CREATE INDEX lines_place ON lines (list, place)")
    old = [(f"code-{r['id']}", r["name"], r["note"]) for r in records(count, note_words=30)]
    for owner in (1, 2):
        optimized.sync_children(
            connection, "lines", "list", owner, COLUMNS, old, order_column="place"
        )
    edited = [
        (code, f"{name} edited", note) if place % 50 == 0 else (code, name, note)
        for place, (code, name, note) in enumerate(old)
    ]
    edited[-1] = ("code-new", "a new line", "")
    return Work(connection, folder, old, edited)


def _run(sync: Callable[..., optimized.Changes]) -> Callable[[Work], Saved]:
    def run(work: Work) -> Saved:
        table: Rows = []
        written = 0
        for rows in (work.edited, work.old):
            changes = sync(work.connection, "lines", "list", 1, COLUMNS, rows, order_column="place")
            written += sum(changes)
            table += work.connection.execute(
                "SELECT place, code, name FROM lines WHERE list = 1 ORDER BY place"
            ).fetchall()
        return Saved(table, written)

    return run


def _close(work: Work) -> None:
    work.connection.close()
    work.folder.cleanup()


SUITE = Suite(
    technique="database.diff_write",
    variants=(
        Variant("replace all", _run(baseline.sync_children), setup=_open, teardown=_close),
        Variant("write changes", _run(optimized.sync_children), setup=_open, teardown=_close),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 2_000, "large": lambda: 8_000},
    equivalent=lambda a, b: a.table == b.table,
    observe=lambda saved: {"rows_written": saved.written},
    time_is_secondary=True,
    notes="file database, WAL; two saves a run; reading the list back is part of both times",
)
