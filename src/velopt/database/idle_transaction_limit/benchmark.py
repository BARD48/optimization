"""A transaction is forgotten, and somebody else wants the row it has locked."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import Scratch, scratch, unavailable

#: Longer than the short pause between two statements, also on a busy machine.
LIMIT_SECONDS = 0.05


@dataclass(frozen=True)
class Load:
    rows: int
    patience_seconds: float


@dataclass(frozen=True)
class Outcome:
    values: list[tuple[int, int]]
    gave_up: int
    waited_ms: float


@dataclass
class State:
    load: Load
    schema: Any
    db: Scratch
    connection: Any


def _setup(load: Load) -> State:
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    connection.execute("CREATE TABLE item (id integer PRIMARY KEY, n integer NOT NULL)")
    connection.execute("INSERT INTO item SELECT n, 0 FROM generate_series(1, %s) n", (load.rows,))
    milliseconds = str(round(load.patience_seconds * 1000))
    connection.execute("SELECT set_config('lock_timeout', %s, false)", (milliseconds,))
    return State(load, schema, db, connection)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(guarded: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        import psycopg

        from velopt.database.idle_transaction_limit import baseline, optimized

        update = "UPDATE item SET n = n + 1 WHERE id = %s"
        state.connection.execute("UPDATE item SET n = 0")
        gave_up, waited = 0, 0.0
        for key in range(1, state.load.rows + 1):
            forgotten = baseline.open_session(state.db.dsn)
            if guarded:
                optimized.guard_session(forgotten, LIMIT_SECONDS)
            forgotten.execute(update, (key,))  # and nobody ever commits
            start = time.perf_counter()
            try:
                state.connection.execute(update, (key,))
            except psycopg.errors.LockNotAvailable:
                gave_up += 1
                forgotten.close()  # an operator had to find it and end it
                state.connection.execute(update, (key,))
            waited += time.perf_counter() - start
            forgotten.close()
        values = state.connection.execute("SELECT id, n FROM item ORDER BY id").fetchall()
        return Outcome(values, gave_up, waited / state.load.rows * 1000)

    return run


SUITE = Suite(
    technique="database.idle_transaction_limit",
    variants=(
        Variant("no limit", _variant(False), _setup, _teardown, unavailable),
        Variant("limit", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: Load(1, 0.15),
        "medium": lambda: Load(2, 0.25),
        "large": lambda: Load(3, 0.3),
    },
    equivalent=lambda a, b: a.values == b.values,
    observe=lambda outcome: {"gave_up": outcome.gave_up, "mean_wait_ms": outcome.waited_ms},
    time_is_secondary=True,
    notes="without a limit the wait ends only because the waiting side gives up",
)
