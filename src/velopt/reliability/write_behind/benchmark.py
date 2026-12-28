"""Page views counted in SQLite, one transaction for each or one for many."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.reliability.write_behind.baseline import WriteThrough
from velopt.reliability.write_behind.optimized import WriteBehind


class Views:
    """A table of counters. ``write`` is one transaction."""

    def __init__(self, events: list[str]) -> None:
        self.events, self.writes = events, 0
        self._folder = tempfile.TemporaryDirectory()
        path = Path(self._folder.name) / "views.db"
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute("CREATE TABLE views (page TEXT PRIMARY KEY, count INTEGER NOT NULL)")

    def write(self, sums: Mapping[str, float]) -> None:
        self.writes += 1
        self._db.execute("BEGIN IMMEDIATE")
        self._db.executemany(
            "INSERT INTO views VALUES (?, ?)"
            " ON CONFLICT (page) DO UPDATE SET count = count + excluded.count",
            sums.items(),
        )
        self._db.execute("COMMIT")

    def begin(self) -> None:
        self.writes = 0
        self._db.execute("DELETE FROM views")

    def counts(self) -> dict[str, int]:
        return dict(self._db.execute("SELECT page, count FROM views"))

    def close(self) -> None:
        self._db.close()
        self._folder.cleanup()


@dataclass(frozen=True)
class Counted:
    counts: dict[str, int]
    writes: int


def _through(views: Views) -> Counted:
    views.begin()
    counter = WriteThrough(views.write)
    for page in views.events:
        counter.add(page)
    return Counted(views.counts(), views.writes)


def _behind(views: Views) -> Counted:
    views.begin()
    with WriteBehind(views.write, max_events=1000) as counter:
        for page in views.events:
            counter.add(page)
    return Counted(views.counts(), views.writes)


SUITE = Suite(
    technique="reliability.write_behind",
    variants=(
        Variant("write each event", _through, Views, Views.close),
        Variant("write behind", _behind, Views, Views.close),
    ),
    datasets={
        "small": lambda: words(100),
        "medium": lambda: words(600),
        "large": lambda: words(3_000),
    },
    equivalent=lambda a, b: a.counts == b.counts,
    observe=lambda counted: {"transactions": counted.writes},
    notes="WAL without a disk flush for each transaction; with one, the difference grows",
)
