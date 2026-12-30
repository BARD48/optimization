"""Simulated retrieval: a component is dropped that alone finds a few right answers."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.at_risk_slice import baseline, optimized

MARGIN = 0.05
Run = tuple[dict[int, optimized.ReferenceCase], dict[int, float]]


def simulate(cases: int, only_words: float, seed: int) -> Run:
    """Two retrievers, "words" and "meaning". The candidate keeps only "meaning".

    ``only_words`` is the share of cases that "words" alone finds, and that are therefore lost.
    """
    pick = random.Random(f"{cases}/{only_words}/{seed}")
    reference, candidate = {}, {}
    for number in range(cases):
        draw = pick.random()
        if draw < only_words:
            found = frozenset({"words"})
        elif draw < 0.85:
            found = frozenset({"meaning"} if pick.random() < 0.5 else {"meaning", "words"})
        else:
            found = frozenset()
        reference[number] = optimized.ReferenceCase(float(bool(found)), found)
        candidate[number] = float("meaning" in found)
    return reference, candidate


@dataclass(frozen=True)
class Judged:
    loses: bool
    passed: bool


def _data(cases: int, changes: int) -> list[tuple[bool, Run]]:
    """Every other change loses a small kind of case; the rest is harmless."""
    return [(bool(n % 2), simulate(cases, 0.04 if n % 2 else 0.0, seed=n)) for n in range(changes)]


def _average(data: list[tuple[bool, Run]]) -> list[Judged]:
    return [
        Judged(
            loses,
            baseline.average_passes(
                {case: r.score for case, r in reference.items()}, candidate, margin=MARGIN
            ),
        )
        for loses, (reference, candidate) in data
    ]


def _sliced(data: list[tuple[bool, Run]]) -> list[Judged]:
    results = []
    for loses, (reference, candidate) in data:
        plan = optimized.plan_gate(
            reference, {"only words": optimized.only_found_by("words")}, margin=MARGIN
        )
        decision = plan.judge(candidate)
        # A harmless change leaves nothing in the slice; then there is nothing to gate.
        empty = decision.slices["only words"].cases == 0
        passed = decision.verdict == "pass" or (empty and decision.whole.verdict == "pass")
        results.append(Judged(loses, passed))
    return results


def same_cases(expected: list[Judged], result: list[Judged]) -> bool:
    """Both judge the same changes; on harmless ones they must agree."""
    return [j.loses for j in expected] == [j.loses for j in result] and all(
        a.passed == b.passed for a, b in zip(expected, result, strict=True) if not a.loses
    )


def _facts(judged: list[Judged]) -> Mapping[str, float]:
    return {
        "losses_passed": sum(j.loses and j.passed for j in judged),
        "harmless_refused": sum(not j.loses and not j.passed for j in judged),
        "changes": len(judged),
    }


SUITE = Suite(
    technique="measurement.at_risk_slice",
    variants=(Variant("average only", _average), Variant("average and slice", _sliced)),
    datasets={
        "small": lambda: _data(300, 4),
        "medium": lambda: _data(2_000, 6),
        "large": lambda: _data(10_000, 6),
    },
    equivalent=same_cases,
    observe=_facts,
    time_is_secondary=True,
    notes="every other change drops a component that alone finds 4 % of the right answers",
)
