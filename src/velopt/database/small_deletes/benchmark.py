"""Delete the older half of a log. The point is how much one transaction holds, not the time."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.small_deletes import baseline, optimized


class Logs(NamedTuple):
    full: sqlite3.Connection
    work: sqlite3.Connection


class Deleted(NamedTuple):
    rows: int
    left: tuple[int, int]
    largest: int


def _open(count: int) -> Logs:
    full = sqlite3.connect(":memory:")
    full.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, day INTEGER, note TEXT)")
    full.executemany(
        "INSERT INTO events (day, note) VALUES (?, ?)",
        ((n * 7919 % 100, f"event {n} " * 5) for n in range(count)),
    )
    full.execute("CREATE INDEX events_day ON events (day)")
    full.commit()
    return Logs(full, sqlite3.connect(":memory:"))


def _run(delete: Callable[..., int]) -> Callable[[Logs], Deleted]:
    def run(logs: Logs) -> Deleted:
        """Start from a full copy, delete, and see how many rows each commit made final."""
        logs.full.backup(logs.work)
        sizes, before = [0], logs.work.total_changes

        def seen(statement: str) -> None:
            nonlocal before
            if statement == "COMMIT":
                sizes.append(logs.work.total_changes - before)
                before = logs.work.total_changes

        logs.work.set_trace_callback(seen)
        rows = delete(logs.work, "events", "day < :day", {"day": 50})
        logs.work.set_trace_callback(None)
        left = logs.work.execute("SELECT count(*), sum(id) FROM events").fetchone()
        return Deleted(rows, left, max(sizes))

    return run


def _close(logs: Logs) -> None:
    logs.full.close()
    logs.work.close()


SUITE = Suite(
    technique="database.small_deletes",
    variants=(
        Variant("one delete", _run(baseline.delete_in_batches), setup=_open, teardown=_close),
        Variant("batches", _run(optimized.delete_in_batches), setup=_open, teardown=_close),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 40_000, "large": lambda: 200_000},
    equivalent=lambda a, b: a[:2] == b[:2],
    observe=lambda deleted: {"rows_in_largest_transaction": deleted.largest},
    time_is_secondary=True,
    notes="copying the full table for each run is part of both times",
)
