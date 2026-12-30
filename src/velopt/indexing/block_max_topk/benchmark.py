"""Ranked queries over a made-up corpus: score every match, or skip hopeless blocks."""

from __future__ import annotations

import math
import random
from collections import Counter

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.block_max_topk import baseline
from velopt.indexing.block_max_topk.optimized import BlockMaxIndex, TopHits

Documents = list[dict[str, float]]
Queries = list[dict[str, float]]


def corpus(count: int, seed: int = 1) -> Documents:
    """Documents of 5 to 200 words, weighted by BM25. Neighbours share a topic, as in archives."""
    pick = random.Random(seed)
    pool = words(max(5_000, count * 20), seed)
    texts = []
    for number in range(count):
        topic = pool[(number // 100 * 37) % len(pool)]
        chosen = pick.choices(pool, k=int(5 * 40 ** pick.random()))
        texts.append(chosen + [topic] * pick.randrange(6))
    average = sum(map(len, texts)) / count
    holders = Counter(word for text in texts for word in set(text))
    weighted = []
    for text in texts:
        norm = 1.2 * (0.25 + 0.75 * len(text) / average)
        weighted.append(
            {
                word: math.log(1 + (count - holders[word] + 0.5) / (holders[word] + 0.5))
                * (times * 2.2 / (times + norm))
                for word, times in Counter(text).items()
            }
        )
    return weighted


def _data(count: int) -> tuple[Documents, Queries]:
    documents = corpus(count)
    pick = random.Random(count)
    common = [word for word, _ in Counter(w for d in documents for w in d).most_common(300)]
    return documents, [dict.fromkeys(pick.sample(common, 3), 1.0) for _ in range(10)]


def _search(prepared: tuple[baseline.FullIndex | BlockMaxIndex, Queries]) -> list[TopHits]:
    index, queries = prepared
    return [index.search(query, 10) for query in queries]


SUITE = Suite(
    technique="indexing.block_max_topk",
    variants=(
        Variant(
            "score every match",
            _search,
            setup=lambda data: (baseline.FullIndex(data[0]), data[1]),
        ),
        Variant("blocks of 32", _search, setup=lambda data: (BlockMaxIndex(data[0]), data[1])),
        Variant(
            "blocks of 128",
            _search,
            setup=lambda data: (BlockMaxIndex(data[0], block_size=128), data[1]),
        ),
    ),
    datasets={
        "small": lambda: _data(3_000),
        "medium": lambda: _data(10_000),
        "large": lambda: _data(20_000),
    },
    equivalent=lambda expected, result: [a.hits for a in expected] == [b.hits for b in result],
    observe=lambda found: {"documents_scored": sum(hits.scored for hits in found)},
    notes="ten queries of three words, the best ten documents each; indexes are built beforehand",
)
