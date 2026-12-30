"""A table with one long query, one schema change and many short reads."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass(frozen=True)
class Outcome:
    columns: list[str]
    rows_read: set[int]
    longest_read_ms: float
    reads: int


@dataclass
class State:
    long_query_seconds: float
    schema: Any
    connections: list[Any]


def _setup(seconds: float) -> State:
    schema = scratch()
    db = schema.__enter__()
    connections = [db.connect() for _ in range(3)]
    connections[0].execute("CREATE TABLE item AS SELECT n FROM generate_series(1, 10) n")
    return State(seconds, schema, connections)


def _teardown(state: State) -> None:
    for connection in state.connections:
        connection.close()
    state.schema.__exit__(None, None, None)


def _variant(bounded: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        from velopt.database.bounded_lock_wait import baseline, optimized

        long_query, migrator, reader = state.connections
        change = ["ALTER TABLE item ADD COLUMN extra integer"]

        def migrate() -> None:
            if bounded:
                optimized.change_schema(
                    migrator,
                    "extra column",
                    change,
                    lock_seconds=0.005,
                    attempts=10_000,
                    first_pause=0.005,
                    longest_pause=0.02,
                )
            else:
                baseline.alter(migrator, change)

        longest, reads, seen = 0.0, 0, set()
        done = threading.Event()

        def read() -> None:
            nonlocal longest, reads
            while not done.is_set():
                start = time.perf_counter()
                seen.add(reader.execute("SELECT count(n) FROM item").fetchone()[0])
                longest = max(longest, time.perf_counter() - start)
                reads += 1

        threads = [threading.Thread(target=migrate), threading.Thread(target=read)]
        with long_query.transaction():
            long_query.execute("SELECT count(*) FROM item")  # its lock stays until the commit
            for thread in threads:
                thread.start()
            time.sleep(state.long_query_seconds)
        threads[0].join()
        done.set()
        threads[1].join()
        columns = [
            name
            for (name,) in migrator.execute(
                "SELECT attname::text FROM pg_attribute"
                " WHERE attrelid = 'item'::regclass AND attnum > 0 AND NOT attisdropped"
                " ORDER BY attnum"
            )
        ]
        migrator.execute("ALTER TABLE item DROP COLUMN extra; DROP TABLE IF EXISTS schema_change")
        return Outcome(columns, seen, longest * 1000, reads)

    return run


SUITE = Suite(
    technique="database.bounded_lock_wait",
    variants=(
        Variant("wait for the lock", _variant(False), _setup, _teardown, unavailable),
        Variant("short waits", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 0.05, "medium": lambda: 0.2, "large": lambda: 0.6},
    equivalent=lambda a, b: a.columns == b.columns and a.rows_read == b.rows_read,
    observe=lambda outcome: {
        "longest_read_ms": outcome.longest_read_ms,
        "reads": outcome.reads,
    },
    time_is_secondary=True,
    notes="the wall time is mostly the long query; what matters is how long other reads wait",
)
