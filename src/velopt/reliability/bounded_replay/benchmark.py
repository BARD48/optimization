"""A backlog in SQLite, applied as a whole or in blocks. Checkpoints are kept in memory here."""

from __future__ import annotations

import sqlite3
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.reliability.bounded_replay.baseline import replay_all
from velopt.reliability.bounded_replay.optimized import ReplayReport, replay


class MemoryCheckpoint:
    def __init__(self) -> None:
        self.position = self.saves = 0

    def load(self) -> int:
        return self.position

    def save(self, position: int) -> None:
        self.position = position
        self.saves += 1


@dataclass(frozen=True)
class Replayed:
    checksum: int
    report: ReplayReport


def fill(count: int) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("CREATE TABLE log (position INTEGER PRIMARY KEY, entry TEXT NOT NULL)")
    line = text(60)
    connection.executemany(
        "INSERT INTO log VALUES (?, ?)",
        ((number, f"{number} {line}") for number in range(1, count + 1)),
    )
    return connection


def _run(walk: Callable[..., ReplayReport]) -> Callable[[sqlite3.Connection], Replayed]:
    def run(connection: sqlite3.Connection) -> Replayed:
        checksum = 0

        def read(after: int, limit: int) -> list[Any]:
            return connection.execute(
                "SELECT position, entry FROM log WHERE position > ? ORDER BY position LIMIT ?",
                (after, limit),
            ).fetchall()

        def apply(entries: list[str]) -> None:
            nonlocal checksum
            for entry in entries:
                checksum = zlib.crc32(entry.encode(), checksum)

        report = walk(read, apply, MemoryCheckpoint())
        return Replayed(checksum, report)

    return run


SUITE = Suite(
    technique="reliability.bounded_replay",
    variants=(
        Variant("load the backlog", _run(replay_all), fill, sqlite3.Connection.close),
        Variant("blocks of 500", _run(replay), fill, sqlite3.Connection.close),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 10_000, "large": lambda: 50_000},
    equivalent=lambda a, b: (
        (a.checksum, a.report.applied, a.report.position)
        == (b.checksum, b.report.applied, b.report.position)
    ),
    observe=lambda result: {
        "entries_in_memory": result.report.largest_block,
        "checkpoints": result.report.blocks,
    },
    time_is_secondary=True,
    notes="look at the memory: it follows the backlog in one case and the block in the other",
)
