"""Searches by word: few holders are scored one by one, too many go to a coarse ranking."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Iterator
from difflib import SequenceMatcher
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.cap_probe import baseline, optimized
from velopt.indexing.cap_probe.optimized import CappedMatches

CAP = 40


class Data(NamedTuple):
    titles: list[str]
    holders: dict[str, list[int]]
    searches: list[str]


def _data(count: int) -> Data:
    """Four searches: two for common words, which overflow, and two for rare ones."""
    pick = random.Random(count)
    pool = words(count * 5, seed=count)
    titles = [" ".join(pool[at * 5 : at * 5 + 5]) for at in range(count)]
    holders: dict[str, list[int]] = {}
    for number, title in enumerate(titles):
        for word in dict.fromkeys(title.split()):
            holders.setdefault(word, []).append(number)
    ranked = [word for word, _ in Counter(pool).most_common()]
    common = [word for word in ranked if len(holders[word]) > CAP]
    rare = [word for word in ranked if 1 < len(holders[word]) <= CAP]
    return Data(titles, holders, [*common[:2], *pick.sample(rare, 2)])


def _keys(numbers: list[int]) -> Iterator[int]:
    """Keys as they come from an index: one at a time."""
    yield from numbers


def _run(search: Callable[..., CappedMatches[int]], data: Data) -> list[CappedMatches[int]]:
    results = []
    for wanted in data.searches:

        def score(number: int, wanted: str = wanted) -> float:
            return SequenceMatcher(None, data.titles[number], wanted, autojunk=False).ratio()

        def coarse(wanted: str = wanted) -> list[tuple[int, float]]:
            return [(number, 1.0) for number in data.holders[wanted][:CAP]]

        results.append(search(_keys(data.holders[wanted]), CAP, score, coarse))
    return results


def _same(expected: list[CappedMatches[int]], result: list[CappedMatches[int]]) -> bool:
    return [(one.matches, one.overflowed) for one in expected] == [
        (one.matches, one.overflowed) for one in result
    ]


SUITE = Suite(
    technique="indexing.cap_probe",
    variants=(
        Variant("score, then count", partial(_run, baseline.matches_or_overflow)),
        Variant("one key too many", partial(_run, optimized.matches_or_overflow)),
    ),
    datasets={
        "small": partial(_data, 500),
        "medium": partial(_data, 3_000),
        "large": partial(_data, 10_000),
    },
    equivalent=_same,
    observe=lambda results: {
        "scored": sum(one.scored for one in results),
        "overflowed": sum(one.overflowed for one in results),
    },
    notes="cap 40; two of the four searches have more candidates than that",
)
