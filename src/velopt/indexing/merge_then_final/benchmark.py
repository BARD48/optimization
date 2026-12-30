"""Requests of several parts over a small collection, with an expensive comparison at the end."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from operator import mul
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors, words
from velopt.indexing.merge_then_final import baseline
from velopt.indexing.merge_then_final.optimized import CombinedHits, search_parts

K = 10


class Collection(NamedTuple):
    holders: dict[str, list[int]]  # word -> documents, the one with the most uses first
    features: list[list[float]]
    requests: list[tuple[list[str], list[float]]]  # the words that are looked up, and features


class Outcome(NamedTuple):
    answers: list[list[tuple[int, float]]]
    final_items: int


def make(documents: int, requests: int, dimensions: int, seed: int = 1) -> Collection:
    pick = random.Random(seed)
    pool = words(documents * 30, seed)
    holders: dict[str, dict[int, int]] = {}
    for place, word in enumerate(pool):
        uses = holders.setdefault(word, {})
        uses[place // 30] = uses.get(place // 30, 0) + 1
    ordered = {
        word: sorted(uses, key=lambda document: (-uses[document], document))[:60]
        for word, uses in holders.items()
    }
    frequent = sorted(ordered, key=lambda word: (-len(holders[word]), word))[:40]
    wanted = vectors(requests, dimensions, seed + 1)
    return Collection(
        ordered,
        vectors(documents, dimensions, seed),
        [(pick.sample(frequent, 4), features) for features in wanted],
    )


def _with(search: Callable[..., CombinedHits[int]]) -> Callable[[Collection], Outcome]:
    def run(collection: Collection) -> Outcome:
        answers, items = [], 0
        for parts, wanted in collection.requests:

            def final(candidates: Sequence[int], wanted: list[float] = wanted) -> list[float]:
                nonlocal items
                items += len(candidates)
                return [
                    math.fsum(map(mul, wanted, collection.features[document]))
                    for document in candidates
                ]

            answers.append(search(parts, collection.holders.__getitem__, final, K).hits)
        return Outcome(answers, items)

    return run


SUITE = Suite(
    technique="indexing.merge_then_final",
    variants=(
        Variant("each part, then all", _with(baseline.search_each)),
        Variant("merge, then once", _with(search_parts)),
    ),
    datasets={
        "small": lambda: make(200, 4, 64),
        "medium": lambda: make(1_000, 20, 128),
        "large": lambda: make(3_000, 60, 256),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"final_items": outcome.final_items},
    notes="four parts for each request; the final score belongs to the whole request",
)
