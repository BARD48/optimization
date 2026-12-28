"""Updates all over a table, cleaned at the default share of dead rows and at a lower one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

PARTS = 40


@dataclass
class State:
    schema: Any
    connection: Any
    rows: int
    due_at: float


class Result(NamedTuple):
    content: tuple[Any, ...]
    cleanings: int
    bloat: float


def _setup(lower: bool) -> Callable[[int], State]:
    def setup(rows: int) -> State:
        from experiments.database.per_table_maintenance import baseline, optimized

        schema = scratch()
        connection = schema.__enter__().connect()
        # The moment of cleaning is decided below, by the same rule as the server's own.
        connection.execute(
            "CREATE TABLE visit (id integer PRIMARY KEY, place integer, note text)"
            " WITH (autovacuum_enabled = off)"
        )
        connection.execute("CREATE INDEX ON visit (place)")
        connection.execute(
            "INSERT INTO visit SELECT n, n, repeat('x', 100) FROM generate_series(1, %s::int) n",
            (rows,),
        )
        connection.execute("VACUUM ANALYZE visit")
        due_at = baseline.due_at(rows)
        if lower:
            factor = optimized.upkeep_factor(rows, dead_per_hour=0)
            due_at = optimized.set_upkeep(connection, "visit", factor).due_at
        return State(schema, connection, rows, due_at)

    return setup


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _run(state: State) -> Result:
    from experiments.database.per_table_maintenance import optimized

    dead = cleanings = 0
    for part in range(PARTS):
        state.connection.execute(
            "UPDATE visit SET place = %s - place WHERE id %% %s = %s", (state.rows, PARTS, part)
        )
        dead += state.rows // PARTS
        if dead > state.due_at:
            state.connection.execute("VACUUM visit")
            dead, cleanings = 0, cleanings + 1
    content = state.connection.execute(
        "SELECT count(*), sum(id), sum(length(note)) FROM visit"
    ).fetchone()
    bloat = optimized.compare_with_twin(state.connection, "visit").bloat
    return Result(content, cleanings, round(bloat, 3))


SUITE = Suite(
    technique="database.per_table_maintenance",
    variants=(
        Variant("a fifth", _run, _setup(False), _teardown, unavailable),
        Variant("a fiftieth", _run, _setup(True), _teardown, unavailable),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 8_000, "large": lambda: 25_000},
    equivalent=lambda a, b: a.content == b.content,
    observe=lambda r: {"cleanings": r.cleanings, "bloat": r.bloat},
    time_is_secondary=True,
    notes="bloat is the share that a freshly built copy would save, after every row changed",
)
