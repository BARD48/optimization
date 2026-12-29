"""Changes with known truth to a simulated system that does not repeat itself."""

from __future__ import annotations

import random
from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.self_disagreement import baseline, optimized

Output = dict[Hashable, dict[str, Any]]


def simulate(
    seed: int, *, inputs: int = 60, noise: float = 0.4, lost: int = 0, keep: int = 8
) -> Output:
    """One run. Every input has twelve candidates; the best ``keep`` are returned, with noise.

    ``lost`` of the candidates that belong on top are never found: the fault to be noticed.
    """
    pick = random.Random(f"{seed}/{noise}/{lost}")
    result: Output = {}
    for number in range(inputs):
        scored = [(item + pick.gauss(0, noise), item) for item in range(12) if item >= lost]
        result[number] = {"items": [item for _, item in sorted(scored)[:keep]]}
    return result


@dataclass(frozen=True)
class Change:
    harmful: bool
    old: tuple[Output, Output]
    new: tuple[Output, Output]


def _changes(count: int, inputs: int, noise: float) -> list[Change]:
    changes = []
    for number in range(count):
        lost = 2 if number % 2 else 0
        one, two, three, four = (
            simulate(10 * number + run, inputs=inputs, noise=noise, lost=lost if run > 1 else 0)
            for run in range(4)
        )
        changes.append(Change(bool(lost), (one, two), (three, four)))
    return changes


@dataclass(frozen=True)
class Judged:
    harmful: bool
    accepted: bool


def _once(changes: list[Change]) -> list[Judged]:
    return [Judged(c.harmful, not baseline.changed_inputs(c.old[0], c.new[0])) for c in changes]


def _against_itself(changes: list[Change]) -> list[Judged]:
    observables = [optimized.Observable("items", optimized.same_set, margin=0.05)]
    return [
        Judged(
            c.harmful,
            optimized.compare_versions(c.old, c.new, observables, resamples=500).verdict == "pass",
        )
        for c in changes
    ]


def same_cases(expected: list[Judged], result: list[Judged]) -> bool:
    """Both judge the same changes; a harmful one must be accepted by neither."""
    return [j.harmful for j in expected] == [j.harmful for j in result] and not any(
        j.harmful and j.accepted for j in (*expected, *result)
    )


def _facts(judged: list[Judged]) -> Mapping[str, float]:
    return {
        "harmless_refused": sum(not j.harmful and not j.accepted for j in judged),
        "harmful_accepted": sum(j.harmful and j.accepted for j in judged),
        "changes": len(judged),
    }


SUITE = Suite(
    technique="measurement.self_disagreement",
    variants=(
        Variant("one run each, equal?", _once),
        Variant("against its own disagreement", _against_itself),
    ),
    datasets={
        "small": lambda: _changes(4, inputs=40, noise=0.0),
        "medium": lambda: _changes(6, inputs=60, noise=0.4),
        "large": lambda: _changes(10, inputs=150, noise=0.8),
    },
    equivalent=same_cases,
    observe=_facts,
    time_is_secondary=True,
    notes="small repeats itself exactly, where plain equality is enough",
)
