"""Queries with common and rare words: all documents, exact pruning, rare words, strict tiers."""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from experiments.indexing.rare_terms_first.optimized import RareFirstIndex
from experiments.indexing.strict_first_tiers.baseline import ExhaustiveIndex
from experiments.indexing.strict_first_tiers.optimized import StrictFirstIndex
from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.block_max_topk.optimized import BlockMaxIndex

K = 10
Weights = dict[str, float]


class Data(NamedTuple):
    documents: list[Weights]
    queries: list[Weights]


class Ready(NamedTuple):
    search: Callable[[Weights], tuple[list[tuple[int, float]], int]]  # hits, documents scored
    queries: list[Weights]
    truth: list[dict[int, float]]  #: the exact score of every matching document, per query


class Answer(NamedTuple):
    found: list[tuple[list[tuple[int, float]], int]]
    truth: list[dict[int, float]]


def _data(count: int) -> Data:
    """Documents of 10 to 60 words weighted by tf-idf; queries of common and rare words."""
    pick = random.Random(count)
    pool = words(count * 35, seed=count)
    counts = [Counter(pick.choices(pool, k=pick.randint(10, 60))) for _ in range(count)]
    holders = Counter(word for words_of in counts for word in words_of)
    documents = [
        {
            word: math.log(count / holders[word]) * times / (times + 1)
            for word, times in words_of.items()
        }
        for words_of in counts
    ]
    ranked = [word for word, _ in holders.most_common()]
    common, rare = ranked[5:150], ranked[300:3000]
    queries = [
        dict.fromkeys(pick.sample(common, 4 - rares) + pick.sample(rare, rares), 1.0)
        for rares in (0, 1, 2) * 4
    ]
    return Data(documents, queries)


def _ready(data: Data, search: Callable[[Weights], tuple[list[tuple[int, float]], int]]) -> Ready:
    full = ExhaustiveIndex(data.documents)
    return Ready(search, data.queries, [full.scores(query) for query in data.queries])


def _exhaustive(data: Data) -> Ready:
    index = ExhaustiveIndex(data.documents)

    def search(query: Weights) -> tuple[list[tuple[int, float]], int]:
        found = index.search(query, K)
        return found.hits, found.scored

    return _ready(data, search)


def _block_max(data: Data) -> Ready:
    index = BlockMaxIndex(data.documents)

    def search(query: Weights) -> tuple[list[tuple[int, float]], int]:
        found = index.search(query, K)
        return found.hits, found.scored

    return _ready(data, search)


def _rare_first(enough: int, data: Data) -> Ready:
    index = RareFirstIndex(data.documents)

    def search(query: Weights) -> tuple[list[tuple[int, float]], int]:
        found = index.search(query, K, enough=enough)
        return found.hits, found.scored

    return _ready(data, search)


def _tiers(budget: int, data: Data) -> Ready:
    index = StrictFirstIndex(data.documents)

    def search(query: Weights) -> tuple[list[tuple[int, float]], int]:
        found = index.search(query, K, budget=budget)
        return found.hits, found.scored

    return _ready(data, search)


def _run(ready: Ready) -> Answer:
    return Answer([ready.search(query) for query in ready.queries], ready.truth)


def scores_are_right(expected: Answer, result: Answer) -> bool:
    """Every returned document has its exact score, and the order is right.

    This does not say that nothing is missing; ``recall`` shows that.
    """
    return expected.truth == result.truth and all(
        all(math.isclose(truth[document], score) for document, score in hits)
        and hits == sorted(hits, key=lambda hit: (-hit[1], hit[0]))
        and len(hits) == min(K, len(truth))
        for (hits, _), truth in zip(result.found, result.truth, strict=True)
    )


def recall(answer: Answer, rares: int | None = None) -> float:
    """The share of the true best ten that were found; ``rares`` picks one kind of query."""
    kept = wanted = 0
    for number, ((hits, _), truth) in enumerate(zip(answer.found, answer.truth, strict=True)):
        if rares is None or number % 3 == rares:
            best = sorted(truth, key=lambda document: (-truth[document], document))[:K]
            kept += len({document for document, _ in hits}.intersection(best))
            wanted += len(best)
    return kept / wanted


def _facts(answer: Answer) -> dict[str, float]:
    return {
        "recall": recall(answer),
        "recall_no_rare_word": recall(answer, 0),
        "recall_one_rare_word": recall(answer, 1),
        "recall_two_rare_words": recall(answer, 2),
        "documents_scored": sum(scored for _, scored in answer.found),
    }


SUITE = Suite(
    technique="indexing.strict_first_tiers",
    variants=(
        Variant("all documents", _run, setup=_exhaustive),
        Variant("exact pruning by blocks", _run, setup=_block_max),
        Variant("rare words, 200 candidates", _run, setup=partial(_rare_first, 200)),
        Variant("strict tiers, 50 candidates", _run, setup=partial(_tiers, 50)),
        Variant("strict tiers, 200 candidates", _run, setup=partial(_tiers, 200)),
    ),
    datasets={
        "small": partial(_data, 1_000),
        "medium": partial(_data, 5_000),
        "large": partial(_data, 20_000),
    },
    equivalent=scores_are_right,
    observe=_facts,
    notes="not equivalent in full: scores and order are right, but see recall for what is lost",
)
