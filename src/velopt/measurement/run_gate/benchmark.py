"""Accepting every run against checking the conditions, on made-up runs of known quality."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import partial

from velopt.bench import Suite, Variant
from velopt.measurement.run_gate import baseline, optimized


@dataclass(frozen=True)
class Run:
    figure: float
    before: optimized.MachineReading
    after: optimized.MachineReading
    disturbed: bool


@dataclass(frozen=True)
class Accepted:
    undisturbed: tuple[float, ...]
    disturbed: int


def _runs(count: int, seed: int = 1) -> list[Run]:
    """Two runs in three are fine; the others have one of four things wrong with them."""
    pick, runs = random.Random(seed), []
    for number in range(count):
        seconds, own = pick.uniform(5, 50), pick.uniform(4, 40)
        before = optimized.MachineReading(100.0, 5000.0, 10.0, 800.0, 8, 90 << 30, "v1")
        after = optimized.MachineReading(
            100.0 + seconds,
            5000.0 + seconds,
            10.0 + own,
            800.0 + own + seconds * 8 * pick.uniform(0, 0.05),
            8,
            89 << 30,
            "v1",
        )
        disturbed = number % 3 == 2
        if disturbed:
            after = pick.choice(
                (
                    replace(after, all_cpu=(after.all_cpu or 0) + seconds * 4),
                    replace(after, free_disk=1 << 20),
                    replace(after, wall=after.wall - 3600),
                    replace(after, digest="v2"),
                )
            )
        runs.append(Run(pick.random(), before, after, disturbed))
    return runs


def _accept_all(runs: list[Run]) -> Accepted:
    kept = [run for run in runs if baseline.accept(partial(float, run.figure))[1]]
    return _count(kept)


def _gate(runs: list[Run]) -> Accepted:
    kept = []
    for run in runs:
        readings = iter((run.before, run.after))
        with optimized.RunConditions(read=partial(next, readings)) as conditions:
            figure = run.figure
        if conditions.result is not None and conditions.result.valid and figure >= 0:
            kept.append(run)
    return _count(kept)


def _count(kept: list[Run]) -> Accepted:
    return Accepted(
        tuple(run.figure for run in kept if not run.disturbed),
        sum(run.disturbed for run in kept),
    )


def _facts(accepted: Accepted) -> Mapping[str, float]:
    return {"disturbed_runs_accepted": accepted.disturbed, "good_runs": len(accepted.undisturbed)}


SUITE = Suite(
    technique="measurement.run_gate",
    variants=(Variant("accept every run", _accept_all), Variant("check conditions", _gate)),
    datasets={
        "small": lambda: _runs(300),
        "medium": lambda: _runs(3_000),
        "large": lambda: _runs(30_000),
    },
    equivalent=lambda a, b: a.undisturbed == b.undisturbed,
    observe=_facts,
    time_is_secondary=True,
    notes="disturbed_runs_accepted: figures kept although the machine was not fit to measure",
)
