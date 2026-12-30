"""Two copies with a handful of differences, compared row by row and by ranges."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.database.rows_digest import baseline, optimized

COLUMNS = ("name", "team", "score", "note")
Copies = tuple[sqlite3.Connection, sqlite3.Connection]


def _open(count: int) -> Copies:
    rows = [(r["id"], r["name"], r["group"], r["score"], r["note"]) for r in records(count)]
    copies = (sqlite3.connect(":memory:"), sqlite3.connect(":memory:"))
    for connection in copies:
        connection.execute(
            "CREATE TABLE person"
            " (id INTEGER PRIMARY KEY, name TEXT, team TEXT, score REAL, note TEXT)"
        )
        connection.executemany("INSERT INTO person VALUES (?, ?, ?, ?, ?)", rows)
    other = copies[1]
    other.execute("UPDATE person SET score = score + 0.001 WHERE id = ?", (count // 3,))
    other.execute("DELETE FROM person WHERE id = ?", (count // 2,))
    other.execute("INSERT INTO person VALUES (?, 'new', 'group-1', 0.5, '')", (count + 5,))
    for connection in copies:
        connection.commit()
    return copies


def _close(copies: Copies) -> None:
    for connection in copies:
        connection.close()


def _run(
    compare: Callable[..., optimized.Differences], **options: int
) -> Callable[[Copies], object]:
    return lambda copies: compare(*copies, "person", "id", COLUMNS, **options)


SUITE = Suite(
    technique="database.rows_digest",
    variants=(
        Variant("fetch all rows", _run(baseline.compare_by_fetching), _open, _close),
        Variant(
            "digest per range", _run(optimized.compare_tables, rows_per_range=200), _open, _close
        ),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 15_000, "large": lambda: 30_000},
    equivalent=lambda a, b: (a.missing, a.extra, a.changed) == (b.missing, b.extra, b.changed),
    observe=lambda found: {"rows_sent": found.rows_sent},
    time_is_secondary=True,
    notes="both copies are in this process, so sending a row costs nothing here, while the digests"
    " are computed by Python",
)
