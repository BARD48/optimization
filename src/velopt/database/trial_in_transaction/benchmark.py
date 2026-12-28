"""The plan with a new index: made live and dropped again, or tried in a transaction."""

from __future__ import annotations

import warnings
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

QUERY = "SELECT id FROM job WHERE owner = 7"
CHANGE = ["CREATE INDEX job_owner ON job (owner)"]


@dataclass(frozen=True)
class Outcome:
    plan: str
    seen_by_others: int


@dataclass
class State:
    schema: Any
    place: Any
    other: Any


def _setup(rows: int) -> State:
    schema = scratch()
    place = schema.__enter__()
    other = place.connect()
    other.execute(
        "CREATE TABLE job AS SELECT n AS id, n %% 500 AS owner FROM generate_series(1, %s::int) n",
        (rows,),
    )
    other.execute("ANALYZE job")
    return State(schema, place, other)


def _teardown(state: State) -> None:
    state.other.close()
    state.schema.__exit__(None, None, None)


def _inspect(state: State) -> Callable[[Any], Outcome]:
    def inspect(session: Any) -> Outcome:
        rows = session.execute(f"EXPLAIN (COSTS OFF) {QUERY}").fetchall()
        found = state.other.execute("SELECT to_regclass('job_owner')").fetchone()[0]
        return Outcome("\n".join(line for (line,) in rows), int(found is not None))

    return inspect


def _live(state: State) -> Outcome:
    from velopt.database.trial_in_transaction import baseline

    return baseline.change_live(
        state.place.connect, CHANGE, _inspect(state), undo=["DROP INDEX job_owner"]
    )


def _trial(state: State) -> Outcome:
    from velopt.database.trial_in_transaction import optimized

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", optimized.LocksHeldWarning)
        return optimized.trial_change(state.place.connect, CHANGE, _inspect(state)).result


SUITE = Suite(
    technique="database.trial_in_transaction",
    variants=(
        Variant("change live, then undo", _live, _setup, _teardown, unavailable),
        Variant("trial and rollback", _trial, _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 100_000, "large": lambda: 500_000},
    equivalent=lambda a, b: a.plan == b.plan,
    observe=lambda outcome: {"change_seen_by_others": outcome.seen_by_others},
    time_is_secondary=True,
    notes="change_seen_by_others: whether another session saw the new index during the look",
)
