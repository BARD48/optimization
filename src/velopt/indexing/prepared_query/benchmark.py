"""Scoring many short texts against a query: from scratch, with a prepared query, with both."""

from __future__ import annotations

import random

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.prepared_query import baseline
from velopt.indexing.prepared_query.optimized import (
    ItemFeatures,
    MatchScore,
    prepare_item,
    score_all,
)

Data = tuple[list[str], list[str]]


def _data(count: int) -> Data:
    """Texts of a dozen words, some with a number; queries taken from the texts themselves."""
    pick = random.Random(count)
    pool = words(count * 6, seed=count)
    texts = []
    for _ in range(count):
        chosen = pick.choices(pool, k=pick.randint(6, 16))
        if pick.random() < 0.5:
            chosen.insert(pick.randrange(len(chosen)), str(pick.randrange(1990, 2030)))
        texts.append(" ".join(chosen).capitalize())
    queries = [" ".join(texts[pick.randrange(count)].split()[1:5]).upper() for _ in range(3)]
    return queries, texts


def _each_from_scratch(data: Data) -> list[list[MatchScore]]:
    queries, texts = data
    return [baseline.score_all(query, texts) for query in queries]


def _prepared(data: tuple[list[str], list[str] | list[ItemFeatures]]) -> list[list[MatchScore]]:
    queries, texts = data
    return [score_all(query, texts) for query in queries]


SUITE = Suite(
    technique="indexing.prepared_query",
    variants=(
        Variant("each pair from scratch", _each_from_scratch),
        Variant("query prepared", _prepared),
        Variant(
            "query and texts prepared",
            _prepared,
            setup=lambda data: (data[0], [prepare_item(text) for text in data[1]]),
        ),
    ),
    datasets={
        "small": lambda: _data(200),
        "medium": lambda: _data(1_000),
        "large": lambda: _data(3_000),
    },
    notes="three queries a run; the last variant prepares the texts before the clock starts",
)
