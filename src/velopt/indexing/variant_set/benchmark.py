"""A list of search words with six allowed endings, looked for in many short texts."""

from __future__ import annotations

import random
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.variant_set import baseline
from velopt.indexing.variant_set.optimized import VariantMatcher

SUFFIXES = ("s", "es", "ed", "ing", "er", "ly")
Pairs = list[set[tuple[str, str]]]


class Data(NamedTuple):
    wanted: list[str]
    texts: list[list[str]]


def _data(count: int) -> Data:
    """Texts of forty words, a third of them with an ending; eight search words."""
    pick = random.Random(count)
    pool = words(count * 40, seed=count)
    texts = [
        [word + pick.choice(SUFFIXES) if pick.random() < 0.33 else word for word in chosen]
        for chosen in (pick.choices(pool, k=40) for _ in range(count))
    ]
    longer = sorted({word for text in texts for word in text if len(word) > 3})
    return Data(pick.sample(longer, 8), texts)


def _pair_by_pair(data: Data) -> Pairs:
    return [baseline.matches(data.wanted, text, SUFFIXES) for text in data.texts]


def _set_of_forms(data: Data) -> Pairs:
    matcher = VariantMatcher(data.wanted, SUFFIXES)
    return [matcher.matches(text) for text in data.texts]


SUITE = Suite(
    technique="indexing.variant_set",
    variants=(Variant("pair by pair", _pair_by_pair), Variant("set of forms", _set_of_forms)),
    datasets={
        "small": partial(_data, 100),
        "medium": partial(_data, 500),
        "large": partial(_data, 1_500),
    },
    observe=lambda pairs: {"pairs_found": sum(map(len, pairs))},
    notes="the set of forms is built in every run",
)
