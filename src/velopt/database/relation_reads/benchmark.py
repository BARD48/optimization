"""Many queries hit a small table, one reads a large one from below. Who can tell which?"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass
class State:
    schema: Any
    connection: Any
    name: str


class Result(NamedTuple):
    counted: list[int]
    culprits: int


def _flush(connection: Any) -> None:
    """Hand the counts of this session in now and not within a second."""
    connection.execute("SELECT pg_stat_force_next_flush()")
    connection.execute("SELECT 1")


def _setup(rows: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    connection.execute("CREATE TABLE setting AS SELECT n AS id FROM generate_series(1, 200) n")
    connection.execute(
        "CREATE TABLE history AS SELECT n AS id, md5(n::text) AS note"
        " FROM generate_series(1, %s::int) n",
        (rows,),
    )
    connection.execute("VACUUM FULL history")
    _flush(connection)
    return State(schema, connection, db.name)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _work(connection: Any) -> list[int]:
    counted = []
    for table in ("setting",) * 20 + ("history",):
        counted.append(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    _flush(connection)
    return counted


def _one_ratio(state: State) -> Result:
    from velopt.database.relation_reads import baseline

    counted = _work(state.connection)
    baseline.hit_ratio(state.connection)  # a number for everything points at nothing
    return Result(counted, 0)


def _per_relation(state: State) -> Result:
    from velopt.database.relation_reads import optimized

    first = optimized.read_counters(state.connection)
    counted = _work(state.connection)
    report = optimized.read_shares(state.connection, first)
    culprits = [
        one for one in report.relations if one.name.startswith(state.name) and one.times_read > 0.5
    ]
    return Result(counted, len(culprits))


SUITE = Suite(
    technique="database.relation_reads",
    variants=(
        Variant("one ratio", _one_ratio, _setup, _teardown, unavailable),
        Variant("per relation", _per_relation, _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 50_000, "large": lambda: 200_000},
    equivalent=lambda a, b: a.counted == b.counted,
    observe=lambda result: {"relations_named": result.culprits},
    time_is_secondary=True,
    notes="one table is read from below by construction; the question is who names it",
)
