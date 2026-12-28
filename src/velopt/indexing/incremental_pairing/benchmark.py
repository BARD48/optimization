"""Titles arrive one by one; two match when they share at least three words."""

from __future__ import annotations

import random
from collections.abc import Callable, Hashable, Iterable
from functools import partial
from itertools import combinations
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.incremental_pairing import baseline
from velopt.indexing.incremental_pairing.optimized import Pair, PairKeeper

Title = frozenset[str]


class Found(NamedTuple):
    pairs: set[Pair]
    compared: int


def _data(count: int) -> list[Title]:
    """Titles of four to eight words; one in ten repeats most of an earlier one."""
    pick = random.Random(count)
    pool = sorted(set(words(count * 30, seed=count)))
    titles: list[Title] = []
    for number in range(count):
        chosen = pick.sample(pool, pick.randint(4, 8))
        if number % 10 == 9:
            chosen[:3] = pick.sample(sorted(pick.choice(titles)), 3)
        titles.append(frozenset(chosen))
    return titles


def _matches(a: Title, b: Title) -> bool:
    return len(a & b) >= 3


def _two_words(title: Title) -> list[tuple[str, str]]:
    """Titles with three words in common share these pairs of words, and few others do."""
    return list(combinations(sorted(title), 2))


def _with_all(titles: list[Title]) -> Found:
    keeper = baseline.AllPairs(_matches)
    for number, title in enumerate(titles):
        keeper.put(number, title)
    return Found(keeper.pairs(), keeper.compared)


def _with_keys(keys: Callable[[Title], Iterable[Hashable]], titles: list[Title]) -> Found:
    keeper = PairKeeper(keys, _matches)
    for number, title in enumerate(titles):
        keeper.put(number, title)
    return Found(keeper.pairs(), keeper.compared)


SUITE = Suite(
    technique="indexing.incremental_pairing",
    variants=(
        Variant("compare with all", _with_all),
        Variant("key: a word", partial(_with_keys, frozenset)),
        Variant("key: two words", partial(_with_keys, _two_words)),
    ),
    datasets={
        "small": partial(_data, 200),
        "medium": partial(_data, 500),
        "large": partial(_data, 1_000),
    },
    equivalent=lambda expected, result: expected.pairs == result.pairs,
    observe=lambda found: {"compared": found.compared, "pairs": len(found.pairs)},
    notes="items are added one at a time; both kinds of keys are complete for this rule",
)
