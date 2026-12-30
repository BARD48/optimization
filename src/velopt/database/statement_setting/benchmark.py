"""Queries with a setting of their own, on a session that has a value already."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass(frozen=True)
class Outcome:
    rows: list[tuple[Any, ...]]
    changed_outside: int


@dataclass
class State:
    queries: int
    schema: Any
    connection: Any


def _setup(queries: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    return State(queries, schema, db.connect())


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(local: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        from velopt.database.statement_setting import baseline, optimized

        change = optimized.with_setting if local else baseline.session_setting
        connection, rows, changed = state.connection, [], 0
        for number in range(state.queries):
            connection.execute("SET work_mem = '8MB'")  # what this session wants
            with change(connection, "work_mem", f"{16 + number % 4}MB"):
                rows += connection.execute(
                    "SELECT current_setting('work_mem'), n FROM generate_series(1, 3) n"
                    " ORDER BY n DESC"
                ).fetchall()
            after = connection.execute("SELECT current_setting('work_mem')").fetchone()
            changed += after != ("8MB",)
        return Outcome(rows, changed)

    return run


SUITE = Suite(
    technique="database.statement_setting",
    variants=(
        Variant("set and reset", _variant(False), _setup, _teardown, unavailable),
        Variant("for the block", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 4, "medium": lambda: 20, "large": lambda: 60},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda outcome: {"changed_outside": outcome.changed_outside},
    time_is_secondary=True,
    notes="changed_outside: how often the session's own value was gone afterwards",
)
