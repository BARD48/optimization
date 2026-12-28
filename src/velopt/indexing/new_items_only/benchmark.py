"""A search in three passes: a first pool, a wider one, and one that brings nothing new."""

from __future__ import annotations

import random
from collections.abc import Sequence
from difflib import SequenceMatcher
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.new_items_only import baseline
from velopt.indexing.new_items_only.optimized import Rescorer

Ranking = list[tuple[str, float]]


class Data(NamedTuple):
    query: str
    pools: list[list[str]]


class Result(NamedTuple):
    rankings: list[Ranking]
    scored: int


class Scorer:
    """An expensive comparison of texts with the query; counts what it is given."""

    def __init__(self, query: str) -> None:
        self.query = query
        self.scored = 0

    def __call__(self, texts: Sequence[str]) -> list[float]:
        self.scored += len(texts)
        return [SequenceMatcher(None, text, self.query, autojunk=False).ratio() for text in texts]


def _data(count: int) -> Data:
    """The second pool adds a quarter to the first; the third has the same texts, reordered."""
    pick = random.Random(count)
    pool = words(count * 12, seed=count)
    texts = [" ".join(pick.choices(pool, k=10)) for _ in range(count + count // 4)]
    return Data(" ".join(pick.choices(pool, k=10)), [texts[:count], texts, texts[::-1]])


def _score_all(data: Data) -> Result:
    scorer = Scorer(data.query)
    return Result([baseline.rank_all(scorer, pool) for pool in data.pools], scorer.scored)


def _score_new(data: Data) -> Result:
    scorer = Scorer(data.query)
    rescorer = Rescorer(scorer)
    return Result([rescorer.rank(pool) for pool in data.pools], scorer.scored)


SUITE = Suite(
    technique="indexing.new_items_only",
    variants=(Variant("whole pool", _score_all), Variant("new items only", _score_new)),
    datasets={
        "small": partial(_data, 20),
        "medium": partial(_data, 100),
        "large": partial(_data, 400),
    },
    equivalent=lambda expected, result: expected.rankings == result.rankings,
    observe=lambda result: {"items_scored": result.scored},
    notes="three passes a run; all three rankings are compared",
)
