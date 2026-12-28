"""Mark profiles as seen, twenty at a time, when a profile is a row of some kilobytes."""

from __future__ import annotations

import random
import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.side_table import baseline, optimized

GROUP = 20


class Work(NamedTuple):
    connection: sqlite3.Connection
    log: Path
    folder: tempfile.TemporaryDirectory[str]
    values: Any
    visits: list[tuple[int, int]]


class Seen(NamedTuple):
    rows: list[Any]
    log_bytes: int


def _open(side: bool) -> Callable[[int], Work]:
    def setup(profiles: int) -> Work:
        folder = tempfile.TemporaryDirectory()
        path = Path(folder.name) / "profiles.db"
        connection = sqlite3.connect(path)
        for setting in ("journal_mode = WAL", "synchronous = NORMAL", "wal_autocheckpoint = 0"):
            connection.execute(f"PRAGMA {setting}")
        seen = "" if side else ", seen INTEGER"
        connection.execute(f"CREATE TABLE profiles (id INTEGER PRIMARY KEY, body TEXT{seen})")
        connection.executemany(
            "INSERT INTO profiles (body) VALUES (?)",
            ((f"profile {n} " * 200,) for n in range(profiles)),
        )
        connection.commit()
        values: Any = baseline.ColumnValues(connection, "profiles", "id", "seen")
        if side:
            values = optimized.SideValues(connection, "profiles", "id", "seen")
            values.create()
        pick = random.Random(profiles)
        visits = [(pick.randint(1, profiles), minute) for minute in range(profiles)]
        return Work(connection, path.with_name("profiles.db-wal"), folder, values, visits)

    return setup


def run(work: Work) -> Seen:
    """Start with an empty log, store the visits group by group, and look at the result."""
    work.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    for start in range(0, len(work.visits), GROUP):
        work.values.set_many(work.visits[start : start + GROUP])
    log_bytes = work.log.stat().st_size
    rows = work.connection.execute(f"SELECT id, seen FROM {work.values.view} ORDER BY id")
    return Seen(rows.fetchall(), log_bytes)


def _close(work: Work) -> None:
    work.connection.close()
    work.folder.cleanup()


SUITE = Suite(
    technique="database.side_table",
    variants=(
        Variant("in the wide row", run, setup=_open(side=False), teardown=_close),
        Variant("side table", run, setup=_open(side=True), teardown=_close),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 4_000, "large": lambda: 15_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda seen: {"log_bytes": seen.log_bytes},
    notes="file database, WAL; each run also empties the log and reads all values back",
)
