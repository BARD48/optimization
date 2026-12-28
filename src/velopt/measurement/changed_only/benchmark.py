"""A last step that changes one output in twelve, judged by a scorer with noise."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.changed_only.baseline import compare_all
from velopt.measurement.changed_only.optimized import compare_changed

NOISE, TIMES = 0.15, 8
Outputs = dict[int, float]  #: case -> the true quality of its output


@dataclass(frozen=True)
class Versions:
    before: Outputs
    after: Outputs


@dataclass(frozen=True)
class Outcome:
    exact: float  #: with a scorer that never errs
    error: float  #: typical error with the noisy one, over ``TIMES`` comparisons
    scorer_calls: int  #: of each comparison


class Scorer:
    def __init__(self, noise: float, seed: int = 0) -> None:
        self.calls, self._draw, self._noise = 0, random.Random(seed).gauss, noise

    def __call__(self, case: int, quality: float) -> float:
        self.calls += 1
        return quality + (self._draw(0, self._noise) if self._noise else 0.0)


def make_versions(count: int, seed: int = 1) -> Versions:
    pick = random.Random(seed)
    before = {case: pick.random() for case in range(count)}
    after = dict(before)
    for case in pick.sample(range(count), count // 12):
        after[case] = before[case] + pick.uniform(-0.05, 0.25)
    return Versions(before, after)


Compare = Callable[[Outputs, Outputs, Scorer], float]


def _judge(compare: Compare) -> Callable[[Versions], Outcome]:
    def run(versions: Versions) -> Outcome:
        exact = compare(versions.before, versions.after, Scorer(0))
        scorers = [Scorer(NOISE, seed) for seed in range(TIMES)]
        found = [compare(versions.before, versions.after, scorer) for scorer in scorers]
        error = math.sqrt(sum((value - exact) ** 2 for value in found) / TIMES)
        return Outcome(round(exact, 9), error, scorers[0].calls)

    return run


def _changed(before: Outputs, after: Outputs, scorer: Scorer) -> float:
    return compare_changed(before, after, scorer).mean_difference or 0.0


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "scorer_calls": outcome.scorer_calls,
        "error_pct_of_effect": round(100 * outcome.error / abs(outcome.exact), 1),
    }


SUITE = Suite(
    technique="measurement.changed_only",
    variants=(
        Variant("score all", _judge(compare_all)),
        Variant("score changed", _judge(_changed)),
    ),
    datasets={
        "small": lambda: make_versions(1_200),
        "medium": lambda: make_versions(6_000),
        "large": lambda: make_versions(30_000),
    },
    equivalent=lambda a, b: a.exact == b.exact,
    observe=_facts,
    time_is_secondary=True,
    notes="with a scorer that never errs both give the same; a real scorer costs far more per call",
)
