"""Simulated multi-stage selections: the end score, and the stage that lost each item."""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.first_loss_stage import baseline, optimized


@dataclass(frozen=True)
class Scored:
    found: int
    total: int
    stages_named: int


def selections(count: int, seed: int = 1) -> list[optimized.SelectionCase]:
    pick = random.Random(seed)
    cases = []
    for number in range(count):
        corpus = list(range(500))
        right = pick.randrange(500)
        found = pick.sample(corpus, 60)
        if pick.random() < 0.9 and right not in found:
            found[pick.randrange(60)] = right
        filtered = [item for item in found[:50] if pick.random() < 0.95]
        reranked = sorted(filtered[:30], key=lambda item: pick.random() - 0.7 * (item == right))
        cases.append(
            optimized.SelectionCase(
                [[right]],
                [
                    optimized.SelectionStage("find", number, found, limit=50),
                    optimized.SelectionStage("filter", number, filtered, limit=30),
                    optimized.SelectionStage("rerank", number, reranked, limit=5),
                ],
            )
        )
    return cases


def _end_only(cases: list[optimized.SelectionCase]) -> Scored:
    return Scored(*baseline.end_recall(cases), 0)


def _followed(cases: list[optimized.SelectionCase]) -> Scored:
    report = optimized.first_loss(cases)
    named = sum(1 for lost in report.by_stage().values() if lost)
    return Scored(sum(report.survived.values()), sum(report.total.values()), named)


SUITE = Suite(
    technique="measurement.first_loss_stage",
    variants=(Variant("end score", _end_only), Variant("first loss", _followed)),
    datasets={
        "small": lambda: selections(200),
        "medium": lambda: selections(1_000),
        "large": lambda: selections(5_000),
    },
    equivalent=lambda a, b: (a.found, a.total) == (b.found, b.total),
    observe=lambda scored: {"found": scored.found, "stages_named": scored.stages_named},
    time_is_secondary=True,
    notes="stages_named: stages to which lost items were attributed",
)
