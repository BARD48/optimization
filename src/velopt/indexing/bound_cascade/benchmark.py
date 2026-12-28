"""Near duplicates among short titles, and the best match for a misspelt one."""

from __future__ import annotations

import random
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.bound_cascade import baseline, optimized

Data = tuple[list[str], list[str]]


def _misspell(pick: random.Random, title: str) -> str:
    letters = list(title)
    for _ in range(pick.randint(1, 3)):
        letters[pick.randrange(len(letters))] = pick.choice("aeiou x")
    return "".join(letters)


def _data(count: int) -> Data:
    """Titles of two to six words; one in ten is a misspelt copy of another."""
    pick = random.Random(count)
    pool = words(count * 4, seed=count)
    titles = [" ".join(pick.choices(pool, k=pick.randint(2, 6))) for _ in range(count)]
    for index in range(9, count, 10):
        titles[index] = _misspell(pick, titles[index - 5])
    return titles, [_misspell(pick, title) for title in pick.sample(titles, 3)]


def _run(module: Any, data: Data) -> tuple[Any, Any]:
    titles, queries = data
    return (
        module.similar_pairs(titles, 0.8),
        [module.best_match(query, titles, 0.6) for query in queries],
    )


def _same(expected: tuple[Any, Any], result: tuple[Any, Any]) -> bool:
    return expected[0].pairs == result[0].pairs and [
        (best.index, best.score) for best in expected[1]
    ] == [(best.index, best.score) for best in result[1]]


SUITE = Suite(
    technique="indexing.bound_cascade",
    variants=(
        Variant("compare all", lambda data: _run(baseline, data)),
        Variant("bounds first", lambda data: _run(optimized, data)),
    ),
    datasets={
        "small": lambda: _data(25),
        "medium": lambda: _data(60),
        "large": lambda: _data(100),
    },
    equivalent=_same,
    observe=lambda found: {
        "exact_comparisons": found[0].exact + sum(best.exact for best in found[1])
    },
    notes="all pairs from 0.8 on, and three searches for the best title from 0.6 on",
)
