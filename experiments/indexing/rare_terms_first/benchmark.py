"""Ranked queries with all terms and with the rarest ones: time, and how much is lost."""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from experiments.indexing.rare_terms_first.baseline import FullIndex
from experiments.indexing.rare_terms_first.optimized import RareFirstIndex, TieredHits
from velopt.bench import Suite, Variant
from velopt.bench.data import words

K = 10
Weights = dict[str, float]


class Data(NamedTuple):
    documents: list[Weights]
    queries: list[Weights]


class Ready(NamedTuple):
    search: Callable[[Weights], TieredHits]
    queries: list[Weights]
    truth: list[dict[int, float]]  #: the exact score of every matching document, per query


class Answer(NamedTuple):
    found: list[TieredHits]
    truth: list[dict[int, float]]


def _data(count: int) -> Data:
    """Documents of 10 to 60 words weighted by tf-idf; queries of four words, none of them rare."""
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
    ranked = [word for word, _ in holders.most_common(150)]
    queries = [dict.fromkeys(pick.sample(ranked[5:], 4), 1.0) for _ in range(10)]
    return Data(documents, queries)


def _all_terms(data: Data) -> Ready:
    index = FullIndex(data.documents)
    truth = [index.scores(query) for query in data.queries]
    return Ready(lambda query: index.search(query, K), data.queries, truth)


def _rare_terms(enough: int, data: Data) -> Ready:
    index, full = RareFirstIndex(data.documents), FullIndex(data.documents)
    truth = [full.scores(query) for query in data.queries]
    return Ready(lambda query: index.search(query, K, enough=enough), data.queries, truth)


def _run(ready: Ready) -> Answer:
    return Answer([ready.search(query) for query in ready.queries], ready.truth)


def scores_are_right(expected: Answer, result: Answer) -> bool:
    """Every returned document has its exact score, and the order is right.

    This does not say that nothing is missing; ``recall`` shows that.
    """
    return expected.truth == result.truth and all(
        all(truth[document] == score for document, score in found.hits)
        and found.hits == sorted(found.hits, key=lambda hit: (-hit[1], hit[0]))
        and len(found.hits) == min(K, len(truth))
        for found, truth in zip(result.found, result.truth, strict=True)
    )


def _facts(answer: Answer) -> dict[str, float]:
    kept = wanted = 0
    for found, truth in zip(answer.found, answer.truth, strict=True):
        best = sorted(truth, key=lambda document: (-truth[document], document))[:K]
        kept += len({document for document, _ in found.hits}.intersection(best))
        wanted += len(best)
    return {"recall": kept / wanted, "documents_scored": sum(f.scored for f in answer.found)}


SUITE = Suite(
    technique="indexing.rare_terms_first",
    variants=(
        Variant("all terms", _run, setup=_all_terms),
        Variant("until 20 candidates", _run, setup=partial(_rare_terms, 20)),
        Variant("until 500 candidates", _run, setup=partial(_rare_terms, 500)),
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
