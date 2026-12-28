"""Many threads write through one SQLite connection: a lock around each call, or an owner."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.dedicated_thread.baseline import LockedCalls
from velopt.concurrency.dedicated_thread.optimized import OwnerThread

THREADS = 8


@dataclass(frozen=True)
class Outcome:
    rows: list[tuple[int, str]]
    threads_seen: int


def _connect() -> sqlite3.Connection:
    # The check has to be off for the lock's sake; the owner thread would pass it.
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("CREATE TABLE notes (number INTEGER, text TEXT)")
    return connection


def _variant(make: Callable[[], Any]) -> Callable[[int], Outcome]:
    def run(count: int) -> Outcome:
        seen: set[int] = set()

        def insert(connection: sqlite3.Connection, number: int) -> None:
            seen.add(threading.get_ident())
            connection.execute("INSERT INTO notes VALUES (?, ?)", (number, f"note {number}"))

        def read(connection: sqlite3.Connection) -> list[tuple[int, str]]:
            seen.add(threading.get_ident())
            return connection.execute("SELECT number, text FROM notes ORDER BY number").fetchall()

        with make() as calls, calls.opened(_connect, sqlite3.Connection.close) as connection:

            def part(start: int) -> None:
                for number in range(start, count, THREADS):
                    calls.call(insert, connection, number)

            with ThreadPoolExecutor(THREADS) as pool:
                list(pool.map(part, range(THREADS)))
            rows = calls.call(read, connection)
        return Outcome(rows, len(seen))

    return run


SUITE = Suite(
    technique="concurrency.dedicated_thread",
    variants=(
        Variant("lock around each call", _variant(LockedCalls)),
        Variant("owner thread", _variant(OwnerThread)),
    ),
    datasets={
        "small": lambda: 200,
        "medium": lambda: 1_000,
        "large": lambda: 2_500,
    },
    equivalent=lambda expected, result: expected.rows == result.rows,
    observe=lambda outcome: {"threads_seen": outcome.threads_seen},
    time_is_secondary=True,
    notes="threads_seen is how many threads the library was called from; the owner costs time",
)
