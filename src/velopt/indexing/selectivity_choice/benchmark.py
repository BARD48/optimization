"""The newest twenty items for common, middling and rare terms."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Hashable
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.selectivity_choice import baseline
from velopt.indexing.selectivity_choice.optimized import AdaptiveLookup

LIMIT = 20


class Data(NamedTuple):
    items: list[tuple[int, list[str]]]
    terms: list[str]


class Ready(NamedTuple):
    lookup: Any
    terms: list[str]


class Found(NamedTuple):
    items: list[list[Hashable]]
    scans: int


def _data(count: int) -> Data:
    """Items of ten words; ten terms from the most common to one that occurs once."""
    pick = random.Random(count)
    pool = words(count * 10, seed=count)
    items = [(number, pool[number * 10 : number * 10 + 10]) for number in range(count)]
    pick.shuffle(items)
    ranked = [word for word, _ in Counter(pool).most_common()]
    return Data(items, [ranked[at * (len(ranked) - 1) // 81] for at in (at**2 for at in range(10))])


def _one_way(ready: Ready, scans: int) -> Found:
    return Found([ready.lookup.newest(term, LIMIT) for term in ready.terms], scans)


def _chosen(ready: Ready) -> Found:
    found = [ready.lookup.newest(term, LIMIT) for term in ready.terms]
    return Found([one.items for one in found], sum(one.path == "scan" for one in found))


SUITE = Suite(
    technique="indexing.selectivity_choice",
    variants=(
        Variant(
            "always probe",
            lambda ready: _one_way(ready, 0),
            setup=lambda data: Ready(baseline.ProbedLookup(data.items), data.terms),
        ),
        Variant(
            "always scan",
            lambda ready: _one_way(ready, len(ready.terms)),
            setup=lambda data: Ready(baseline.ScannedLookup(data.items), data.terms),
        ),
        Variant(
            "chosen by share",
            _chosen,
            setup=lambda data: Ready(AdaptiveLookup(data.items), data.terms),
        ),
    ),
    datasets={
        "small": partial(_data, 5_000),
        "medium": partial(_data, 30_000),
        "large": partial(_data, 100_000),
    },
    equivalent=lambda expected, result: expected.items == result.items,
    observe=lambda found: {"scans": found.scans, "lookups": len(found.items)},
    notes="ten terms of very different frequency; the lookups are built beforehand",
)
