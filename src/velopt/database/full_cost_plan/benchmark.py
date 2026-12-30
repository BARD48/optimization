"""Both explain a query that returns long texts. Who notices the texts?"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

QUERY = "SELECT id, body FROM doc WHERE id > %s ORDER BY id"


@dataclass
class State:
    schema: Any
    connection: Any


class Result(NamedTuple):
    rows: float
    output_bytes: int


def _setup(rows: int) -> State:
    schema = scratch()
    connection = schema.__enter__().connect()
    connection.execute("CREATE TABLE doc (id integer PRIMARY KEY, body text)")
    connection.execute("ALTER TABLE doc ALTER body SET STORAGE EXTERNAL")
    connection.execute(
        "INSERT INTO doc SELECT n, repeat(md5(n::text), 1000) FROM generate_series(1, %s::int) n",
        (rows,),
    )
    connection.execute("ANALYZE doc")
    return State(schema, connection)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _plan_only(state: State) -> Result:
    from velopt.database.full_cost_plan import baseline

    return Result(baseline.explain(state.connection, QUERY, (0,))["Plan"]["Actual Rows"], 0)


def _with_output(state: State) -> Result:
    from velopt.database.full_cost_plan import optimized

    full = optimized.explain_with_output(state.connection, QUERY, (0,))
    return Result(full.plan["Actual Rows"], full.output_bytes)


SUITE = Suite(
    technique="database.full_cost_plan",
    variants=(
        Variant("EXPLAIN ANALYZE", _plan_only, _setup, _teardown, unavailable),
        Variant("with output", _with_output, _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 500, "large": lambda: 2_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda result: {"output_bytes": result.output_bytes},
    time_is_secondary=True,
    notes="the second one is slower because it does the work that the first one leaves out",
)
