"""Timing alone against required work, over runs of which every fourth one skips its work."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.measurement.effect_counters import baseline, optimized

QUERIES = 50


@dataclass(frozen=True)
class Run:
    index: dict[int, range]
    healthy: bool


@dataclass(frozen=True)
class Accepted:
    of_healthy_runs: tuple[int, ...]
    broken_runs: int


def _runs(count: int) -> list[Run]:
    """Every fourth index is empty, as after a load that failed without an error."""
    made = []
    for number in range(count):
        healthy = number % 4 != 3
        rows = {query: range(query, query + 20) for query in range(QUERIES)} if healthy else {}
        made.append(Run(rows, healthy))
    return made


def _search(index: dict[int, range], counter: optimized.WorkCounter | None) -> int:
    found = 0
    for query in range(QUERIES):
        rows = index.get(query, range(0))
        if counter is not None:
            counter.add("rows", len(rows))
        found += sum(rows)
    return found


def _timed(runs: list[Run]) -> Accepted:
    healthy, broken = [], 0
    for run in runs:
        answer, _ = baseline.timed(partial(_search, run.index, None))
        if run.healthy:
            healthy.append(answer)
        else:
            broken += 1
    return Accepted(tuple(healthy), broken)


def _required(runs: list[Run]) -> Accepted:
    healthy, broken = [], 0
    for run in runs:
        counter = optimized.WorkCounter()
        try:
            with optimized.require_work(counter, rows=(1, None)):
                answer = _search(run.index, counter)
        except optimized.WorkMissing:
            continue
        if run.healthy:
            healthy.append(answer)
        else:
            broken += 1
    return Accepted(tuple(healthy), broken)


def _facts(accepted: Accepted) -> Mapping[str, float]:
    return {"broken_runs_accepted": accepted.broken_runs}


SUITE = Suite(
    technique="measurement.effect_counters",
    variants=(Variant("time only", _timed), Variant("required work", _required)),
    datasets={
        "small": lambda: _runs(40),
        "medium": lambda: _runs(400),
        "large": lambda: _runs(4_000),
    },
    equivalent=lambda a, b: a.of_healthy_runs == b.of_healthy_runs,
    observe=_facts,
    time_is_secondary=True,
    notes="broken_runs_accepted: runs over an empty index whose time was taken for a result",
)
