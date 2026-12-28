"""A search over a growing collection: many repeated queries, and a new item now and then."""

from __future__ import annotations

import random
from collections.abc import Callable
from heapq import nsmallest
from typing import Any, NamedTuple

from experiments.caching.match_new_items import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.data import words

K = 10
Item = dict[str, float]
Query = tuple[str, ...]


class Work(NamedTuple):
    items: list[Item]
    steps: list[Query | Item]


class Outcome(NamedTuple):
    answers: list[list[tuple[int, float]]]
    searches: int


def score(query: Query, item: Item) -> float | None:
    """Depends on the query and the item alone: the weights of the words they share."""
    shared = [item[word] for word in query if word in item]
    return sum(shared) if shared else None


def make(items: int, steps: int, seed: int = 1) -> Work:
    """One step in ten adds an item."""
    pick = random.Random(seed)
    pool = words(20_000, seed)

    def item() -> Item:
        return {word: round(pick.random(), 3) for word in pick.choices(pool, k=30)}

    queries = [tuple(pick.sample(pool, 3)) for _ in range(100)]
    first = [item() for _ in range(items)]
    made: list[Query | Item] = [
        item() if pick.random() < 0.1 else queries[min(int(pick.paretovariate(0.8)) - 1, 99)]
        for _ in range(steps)
    ]
    return Work(first, made)


def _with(create: Callable[..., Any]) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        items = list(work.items)
        cache = create(score, K)
        searches = 0

        def search(query: Query) -> list[tuple[int, float]]:
            nonlocal searches
            searches += 1
            scored = [(n, score(query, item)) for n, item in enumerate(items)]
            found = [(n, value) for n, value in scored if value is not None]
            return nsmallest(K, found, key=lambda hit: (-hit[1], hit[0]))

        answers = []
        for step in work.steps:
            if isinstance(step, dict):
                items.append(step)
                cache.added(len(items) - 1, step)
            else:
                answers.append(cache.get(step, search))
        return Outcome(answers, searches)

    return run


SUITE = Suite(
    technique="caching.match_new_items",
    variants=(
        Variant("drop everything", _with(baseline.DropAll)),
        Variant("drop what it can enter", _with(optimized.RankingCache)),
    ),
    datasets={
        "small": lambda: make(200, 200),
        "medium": lambda: make(2_000, 600),
        "large": lambda: make(2_500, 800),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"searches": outcome.searches},
    notes="the score depends on the query and the item alone; with other scores this is wrong",
)
