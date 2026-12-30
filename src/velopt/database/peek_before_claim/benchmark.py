"""A poller whose ticks mostly find nothing."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database.peek_before_claim import baseline, optimized

TABLE = """
CREATE TABLE job (
    id INTEGER PRIMARY KEY, run_at INTEGER NOT NULL, priority INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'waiting'
);
CREATE INDEX job_waiting ON job (run_at) WHERE state = 'waiting';
"""
READY = "state = 'waiting' AND run_at <= :now"
CLAIM = """
UPDATE {table} SET state = 'taken'
WHERE id = (SELECT id FROM {table} WHERE {ready} ORDER BY priority DESC, id LIMIT 1)
RETURNING id, priority
"""


class Counting(sqlite3.Connection):
    opened = 0
    claims = 0

    def execute(self, query: str, *parameters: Any) -> sqlite3.Cursor:
        type(self).claims += query.lstrip().startswith("UPDATE")
        return super().execute(query, *parameters)


@dataclass(frozen=True)
class Outcome:
    claimed: list[tuple[Any, ...]]
    connections: int
    claims: int


@dataclass
class State:
    ticks: int
    folder: tempfile.TemporaryDirectory[str]
    #: Other programs use the database too. Without them SQLite would tidy up its log each time
    #: the last connection closes, which would make the usual way look worse than it is.
    others: sqlite3.Connection

    @property
    def path(self) -> Path:
        return Path(self.folder.name, "jobs.db")


def _setup(ticks: int) -> State:
    folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    connection = sqlite3.connect(Path(folder.name, "jobs.db"))
    connection.execute("PRAGMA journal_mode = WAL")
    connection.executescript(TABLE)
    # History that nobody will claim any more, and one job for every twenty ticks.
    connection.executemany(
        "INSERT INTO job (run_at, priority, state) VALUES (?, ?, 'done')",
        ((n, n % 3) for n in range(ticks * 5)),
    )
    connection.executemany(
        "INSERT INTO job (run_at, priority) VALUES (?, ?)",
        ((n, n % 7) for n in range(10, ticks, 20)),
    )
    connection.commit()
    return State(ticks, folder, connection)


def _teardown(state: State) -> None:
    state.others.close()
    state.folder.cleanup()


def _variant(peek: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        now = 0

        class Count(Counting):  # counts of this run alone
            opened = 0
            claims = 0

        def connect() -> sqlite3.Connection:
            Count.opened += 1
            return sqlite3.connect(state.path, factory=Count)

        make: Any = optimized.PollingClaimer if peek else baseline.PlainClaimer
        poller = make(
            connect, table="job", ready=READY, claim=CLAIM, parameters=lambda: {"now": now}
        )
        claimed = []
        for now in range(state.ticks):  # noqa: B007 - read by the poller's parameters
            row = poller.tick()
            if row is not None:
                claimed.append(row)
        poller.close()
        with state.others as connection:
            connection.execute("UPDATE job SET state = 'waiting' WHERE state = 'taken'")
        return Outcome(claimed, Count.opened, Count.claims)

    return run


SUITE = Suite(
    technique="database.peek_before_claim",
    variants=(
        Variant("claim every tick", _variant(False), _setup, _teardown),
        Variant("ask first", _variant(True), _setup, _teardown),
    ),
    datasets={"small": lambda: 20, "medium": lambda: 60, "large": lambda: 140},
    equivalent=lambda a, b: a.claimed == b.claimed,
    observe=lambda outcome: {
        "connections": outcome.connections,
        "claiming_statements": outcome.claims,
        "claimed": len(outcome.claimed),
    },
    notes="one tick in twenty finds a job; ticks follow each other without a pause",
)
