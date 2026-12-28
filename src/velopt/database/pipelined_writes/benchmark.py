"""Orders, their lines and a note for each line: row by row and in a pipeline."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable
from velopt.database.pipelined_writes import optimized

TABLES = """
CREATE TABLE orders (id bigint PRIMARY KEY, customer text NOT NULL);
CREATE TABLE line (
    id bigint PRIMARY KEY, order_id bigint NOT NULL REFERENCES orders, item text NOT NULL
);
CREATE TABLE note (line_id bigint NOT NULL REFERENCES line, body text NOT NULL);
"""


@dataclass
class State:
    schema: Any
    connection: Any
    steps: list[optimized.Step]


def family(orders: int, lines: int = 4) -> list[optimized.Step]:
    """Parents first. The keys are made here, so no answer is needed to go on."""
    line_ids = [(o * lines + n, o) for o in range(orders) for n in range(lines)]
    return [
        optimized.Step(
            "orders",
            "INSERT INTO orders VALUES (%s, %s)",
            [(o, f"customer {o % 7}") for o in range(orders)],
        ),
        optimized.Step(
            "lines",
            "INSERT INTO line VALUES (%s, %s, %s)",
            [(key, order, f"item {key % 13}") for key, order in line_ids],
        ),
        optimized.Step(
            "notes",
            "INSERT INTO note VALUES (%s, %s)",
            [(key, f"note for {key}") for key, _ in line_ids],
        ),
    ]


def _setup(steps: list[optimized.Step]) -> State:
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    connection.execute(TABLES)
    return State(schema, connection, steps)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(pipeline: bool) -> Callable[[State], tuple[Any, ...]]:
    def run(state: State) -> tuple[Any, ...]:
        from velopt.database.pipelined_writes import baseline

        connection = state.connection
        with connection.transaction(force_rollback=True):
            if pipeline:
                written = optimized.write_family(connection, state.steps)
            else:
                written = baseline.write_rows(connection, state.steps)
            stored = connection.execute(
                "SELECT count(*), md5(string_agg(o::text || l::text || n::text, '|' ORDER BY l.id))"
                " FROM orders o JOIN line l ON l.order_id = o.id JOIN note n ON n.line_id = l.id"
            ).fetchone()
        return written, *stored

    return run


SUITE = Suite(
    technique="database.pipelined_writes",
    variants=(
        Variant("row by row", _variant(False), _setup, _teardown, unavailable),
        Variant("pipeline", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: family(2),
        "medium": lambda: family(10),
        "large": lambda: family(30),
    },
    notes="the gain grows with the distance to the server; this one is usually on the same machine",
)
