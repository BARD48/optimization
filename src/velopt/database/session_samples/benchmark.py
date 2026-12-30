"""The same half second or two, seen by statement totals and by samples."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

_NAMES = ("holder", "waiter", "sleeper")


class Result(NamedTuple):
    added: int
    lock_waits: int
    open_transactions: int


@dataclass
class State:
    schema: Any
    db: Any
    connection: Any
    seconds: float


def _setup(seconds: float) -> State:
    from velopt.database.session_samples import workload

    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    workload.prepare(connection)
    return State(schema, db, connection, seconds)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(sampled: bool) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        from velopt.database.session_samples import SessionSampler, workload
        from velopt.database.session_samples.baseline import Totals

        def connect(name: str) -> Any:
            return state.db.connect(application_name=name)

        def balance() -> int:
            return int(state.connection.execute("SELECT balance FROM account").fetchone()[0])

        before = balance()
        if not sampled:
            totals = Totals()
            added = workload.run(connect, state.seconds, totals) - before
            # Totals have a time per statement and nothing about waits or open transactions.
            return Result(added, 0, 0)
        sampler = SessionSampler(state.db.connect, interval=0.02)
        with sampler.running():
            added = workload.run(connect, state.seconds) - before
        mine = [group for group in sampler.report().groups if group.application in _NAMES]
        return Result(
            added,
            sum(group.wait_type == "Lock" for group in mine),
            sum(group.activity == "idle in transaction" for group in mine),
        )

    return run


SUITE = Suite(
    technique="database.session_samples",
    variants=(
        Variant("totals", _variant(False), _setup, _teardown, unavailable),
        Variant("samples", _variant(True), _setup, _teardown, unavailable),
    ),
    # How long the transaction stays open. The shortest is shorter than the interval: a sample
    # may miss it, and totals are then as good.
    datasets={
        "small": partial(float, 0.2),
        "medium": partial(float, 0.5),
        "large": partial(float, 1.0),
        "brief": partial(float, 0.005),
    },
    equivalent=lambda a, b: a.added == b.added,
    observe=lambda result: {
        "lock_waits_named": result.lock_waits,
        "open_transactions_named": result.open_transactions,
    },
    time_is_secondary=True,
    notes="the question is what each view can name, not which is faster",
)
