"""Several services keep connections open. How many of them can be told apart from outside?"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass
class State:
    schema: Any
    admin: Any
    dsn: str
    #: Part of every label, because other programs may use this server, too.
    name: str
    connections: int


class Result(NamedTuple):
    answers: list[int]
    owners: int


def _setup(connections: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    return State(schema, db.connect(), db.dsn, db.name, connections)


def _teardown(state: State) -> None:
    state.admin.close()
    state.schema.__exit__(None, None, None)


def _variant(labelled: bool) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        from velopt.database.owner_labels import baseline, optimized

        opened: list[Any] = []
        try:
            for number in range(state.connections):
                if labelled:
                    purpose = f"purpose-{number}"
                    one = optimized.labelled_connect(state.dsn, state.name, purpose)
                else:
                    one = baseline.connect(state.dsn)
                opened.append(one)
            answers = [one.execute("SELECT 1").fetchone()[0] for one in opened]
            if labelled:
                groups = optimized.connections_by_owner(state.admin).groups
                owners = len({g.purpose for g in groups if g.service == state.name and g.purpose})
            else:
                baseline.connections_by_state(state.admin)
                owners = 0
            return Result(answers, owners)
        finally:
            for one in opened:
                one.close()

    return run


SUITE = Suite(
    technique="database.owner_labels",
    variants=(
        Variant("anonymous", _variant(False), _setup, _teardown, unavailable),
        Variant("labelled", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 3, "medium": lambda: 6, "large": lambda: 12},
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda result: {"owners_told_apart": result.owners},
    time_is_secondary=True,
    notes="the time is that of opening connections; the label travels with the login",
)
