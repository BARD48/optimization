"""A rare value, asked for on a session that has seen the common one so far."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

QUERY = "SELECT id, note FROM job WHERE status = %s ORDER BY id DESC LIMIT 10"
CALLS = 5


@dataclass(frozen=True)
class Outcome:
    rows: list[tuple[Any, ...]]
    generic_plans: int


@dataclass
class State:
    schema: Any
    connection: Any


def _setup(jobs: int) -> State:
    from velopt.database.custom_plan import baseline

    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    connection.execute(
        "CREATE TABLE job AS SELECT n AS id, repeat('x', 50) AS note,"
        " CASE WHEN n <= 8 THEN 'failed' ELSE 'done' END AS status"
        " FROM generate_series(1, %s::int) n",
        (jobs,),
    )
    connection.execute("CREATE INDEX ON job (id); CREATE INDEX ON job (status)")
    connection.execute("VACUUM ANALYZE job")
    for _ in range(12):
        baseline.run(connection, QUERY, ("done",))
    return State(schema, connection)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _generic_plans(connection: Any) -> int:
    row = connection.execute(
        "SELECT sum(generic_plans) FROM pg_prepared_statements"
        " WHERE statement LIKE 'SELECT id, note%'"
    ).fetchone()
    return int(row[0] or 0)


def _variant(choose: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        from velopt.database.custom_plan import baseline, optimized

        ask = optimized.run_with_plan if choose else baseline.run
        before = _generic_plans(state.connection)
        rows = [row for _ in range(CALLS) for row in ask(state.connection, QUERY, ("failed",))]
        return Outcome(rows, _generic_plans(state.connection) - before)

    return run


SUITE = Suite(
    technique="database.custom_plan",
    variants=(
        Variant("automatic", _variant(False), _setup, _teardown, unavailable),
        Variant("custom plan", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 20_000, "medium": lambda: 80_000, "large": lambda: 150_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda outcome: {"generic_plans": outcome.generic_plans},
    notes=f"{CALLS} calls with the rare value, after a warm-up with the common one",
)
