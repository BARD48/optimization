"""Add up a wide table: complete result against batches. The point is the peak, not the time."""

from __future__ import annotations

import sqlite3
import zlib
from collections.abc import Callable, Generator
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.database.batched_cursor import baseline, optimized

SIZE = 500
QUERY = "SELECT id, name, note FROM entries ORDER BY id"


class Walked(NamedTuple):
    rows: int
    checksum: int
    rows_held: int


def _open(count: int) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, name TEXT, note TEXT)")
    rows = records(min(count, 2000), note_words=40)
    connection.executemany(
        "INSERT INTO entries (name, note) VALUES (?, ?)",
        ((rows[n % len(rows)]["name"], rows[n % len(rows)]["note"]) for n in range(count)),
    )
    connection.commit()
    return connection


def _walk(
    batches: Callable[..., Generator[list[Any], None, None]], *, keeps_all: bool
) -> Callable[[sqlite3.Connection], Walked]:
    def run(connection: sqlite3.Connection) -> Walked:
        rows = checksum = largest = 0
        for batch in batches(connection, QUERY, size=SIZE):
            rows += len(batch)
            largest = max(largest, len(batch))
            for key, name, note in batch:
                checksum = zlib.crc32(note.encode(), checksum ^ key ^ len(name))
        return Walked(rows, checksum, rows if keeps_all else largest)

    return run


SUITE = Suite(
    technique="database.batched_cursor",
    variants=(
        Variant(
            "fetchall",
            _walk(baseline.iter_batches, keeps_all=True),
            setup=_open,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "batches of 500",
            _walk(optimized.iter_batches, keeps_all=False),
            setup=_open,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 20_000, "large": lambda: 100_000},
    equivalent=lambda a, b: a[:2] == b[:2],
    observe=lambda walked: {"rows_held": walked.rows_held},
    time_is_secondary=True,
    notes="look at the Python peak; both variants read every row",
)
