"""Comparisons on simulated machines whose true ratio is known, steady and drifting."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.speed_covariate import baseline, optimized

Trials = list[list[optimized.SpeedRun]]


def simulate(
    truth: float, drift: float, seed: int, pairs: int = 8, noise: float = 0.01
) -> list[optimized.SpeedRun]:
    """Alternating runs of "old" and "new". A cost goes with 1 / speed.

    ``drift`` is the share of speed that the machine loses while "new" is measured, beyond the
    wobble that every run has.
    """
    pick = random.Random(f"{truth}/{drift}/{seed}")
    runs = []
    for pair in range(pairs):
        for name in ("old", "new") if pair % 2 == 0 else ("new", "old"):
            speed = math.exp(pick.gauss(0, 0.04)) * (1 - drift * (name == "new"))
            cost = (truth if name == "new" else 1.0) / speed * math.exp(pick.gauss(0, noise))
            runs.append(optimized.SpeedRun(name, cost, speed))
    return runs


@dataclass(frozen=True)
class Outcome:
    raw: float
    estimate: float | None  #: what this way of working would report


def _data(trials: int, drift: float) -> Trials:
    return [simulate(1.0, drift, seed) for seed in range(trials)]


def _raw(runs: list[optimized.SpeedRun]) -> float:
    logs = {
        name: [math.log(r.measure) for r in runs if r.variant == name] for name in ("old", "new")
    }
    return math.exp(
        math.fsum(logs["new"]) / len(logs["new"]) - math.fsum(logs["old"]) / len(logs["old"])
    )


def _dropping(trials: Trials) -> list[Outcome]:
    results = []
    for runs in trials:
        arms = [
            [(r.measure, r.speed) for r in runs if r.variant == name] for name in ("old", "new")
        ]
        results.append(Outcome(_raw(runs), baseline.ratio_without_drifted(*arms)))
    return results


def _fitting(trials: Trials) -> list[Outcome]:
    found = [
        optimized.adjust_for_speed(runs, reference="old", candidate="new", permutations=200)
        for runs in trials
    ]
    return [Outcome(one.raw, one.ratio) for one in found]


def same_raw(expected: list[Outcome], result: list[Outcome]) -> bool:
    """Neither way may change what was measured; they differ in what they make of it."""
    return len(expected) == len(result) and all(
        math.isclose(a.raw, b.raw, rel_tol=1e-9) for a, b in zip(expected, result, strict=True)
    )


def _facts(results: list[Outcome]) -> Mapping[str, float]:
    known = [abs(one.estimate - 1) for one in results if one.estimate is not None]
    return {
        "answered": len(known),
        "of": len(results),
        "mean_error_pct": round(100 * sum(known) / len(known), 2) if known else -1.0,
    }


SUITE = Suite(
    technique="measurement.speed_covariate",
    variants=(
        Variant("drop drifted runs", _dropping),
        Variant("speed as covariate", _fitting),
    ),
    datasets={
        "small": lambda: _data(5, drift=0.0),
        "medium": lambda: _data(10, drift=0.04),
        "large": lambda: _data(20, drift=0.15),
    },
    equivalent=same_raw,
    observe=_facts,
    time_is_secondary=True,
    notes="the truth is 1; small has a steady machine; -1 means that nothing was answered",
)
