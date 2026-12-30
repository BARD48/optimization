"""The same items are ranked again and again; the parts of their scores arrive in changing order."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.stable_scores import baseline
from velopt.indexing.stable_scores.optimized import rank_key, stable_sum


class Ranking(NamedTuple):
    order: tuple[int, ...]
    scores: tuple[float, ...]


def make(items: int, runs: int = 6) -> list[dict[int, list[float]]]:
    """Items of a few kinds. All items of a kind have the same terms and so the same true score."""
    pick = random.Random(items)
    kinds = [[pick.random() / 7 for _ in range(12)] for _ in range(max(1, items // 8))]
    terms = [kinds[number % len(kinds)] for number in range(items)]
    return [{n: pick.sample(own, len(own)) for n, own in enumerate(terms)} for _ in range(runs)]


def _with(
    add: Callable[[Iterable[float]], float], key: Callable[[float, int], Any]
) -> Callable[[list[dict[int, list[float]]]], list[Ranking]]:
    def run(runs: list[dict[int, list[float]]]) -> list[Ranking]:
        rankings = []
        for items in runs:
            scores = {number: add(terms) for number, terms in items.items()}
            order = sorted(scores, key=lambda number: key(scores[number], number))
            rankings.append(Ranking(tuple(order), tuple(scores[number] for number in order)))
        return rankings

    return run


def _same_but_for_rounding(expected: list[Ranking], result: list[Ranking]) -> bool:
    return all(
        abs(one - other) <= 1e-12 * abs(one)
        for a, b in zip(expected, result, strict=True)
        for one, other in zip(a.scores, b.scores, strict=True)
    )


SUITE = Suite(
    technique="indexing.stable_scores",
    variants=(
        Variant("add as they come", _with(baseline.running_sum, baseline.plain_key)),
        Variant("rounded once", _with(stable_sum, baseline.plain_key)),
        Variant("rounded key", _with(baseline.running_sum, rank_key)),
    ),
    datasets={
        "small": lambda: make(300),
        "medium": lambda: make(4_000),
        "large": lambda: make(20_000),
    },
    equivalent=_same_but_for_rounding,
    observe=lambda rankings: {"different_rankings": len({one.order for one in rankings})},
    time_is_secondary=True,
    notes="six rankings of the same items; there should be one ranking, not six",
)
