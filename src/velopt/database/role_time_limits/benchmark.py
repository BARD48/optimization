"""A statement that runs away, then the next one on the same connection."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

LIMIT_SECONDS = 0.02


@dataclass
class State:
    schema: Any
    db: Any
    connection: Any
    seconds: float


def _setup(limited: bool) -> Callable[[float], State]:
    def setup(seconds: float) -> State:
        import psycopg

        from velopt.database.role_time_limits import baseline, optimized

        schema = scratch()
        db = schema.__enter__()
        db.admin.execute(f"CREATE ROLE {db.name} LOGIN PASSWORD 'only-for-this-benchmark'")
        if limited:
            optimized.limit_role(db.admin, db.name, LIMIT_SECONDS)
        conninfo = psycopg.conninfo.make_conninfo(
            db.dsn, user=db.name, password="only-for-this-benchmark", options=""
        )
        return State(schema, db, baseline.open_session(conninfo), seconds)

    return setup


def _teardown(state: State) -> None:
    state.connection.close()
    state.db.admin.execute(f"DROP ROLE {state.db.name}")
    state.schema.__exit__(None, None, None)


def _run(state: State) -> tuple[Any, ...]:
    import psycopg

    with contextlib.suppress(psycopg.errors.QueryCanceled):
        state.connection.execute("SELECT pg_sleep(%s)", (state.seconds,))
    row: tuple[Any, ...] = state.connection.execute("SELECT 'next in line'").fetchone()
    return row


SUITE = Suite(
    technique="database.role_time_limits",
    variants=(
        Variant("no limit", _run, _setup(False), _teardown, unavailable),
        Variant("limit of the role", _run, _setup(True), _teardown, unavailable),
    ),
    datasets={"small": lambda: 0.1, "medium": lambda: 0.3, "large": lambda: 0.8},
    notes=f"how long the next statement waits; the limit is {LIMIT_SECONDS * 1000:g} ms",
)
