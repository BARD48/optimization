"""Misspelt words looked up in a vocabulary."""

from __future__ import annotations

import random
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.deletion_index import baseline
from velopt.indexing.deletion_index.optimized import FuzzyVocabulary

SYLLABLES = [first + last for first in "bdfgklmnprstvz" for last in "aeiou"]


class Data(NamedTuple):
    vocabulary: list[str]
    asked: list[str]


class Ready(NamedTuple):
    vocabulary: FuzzyVocabulary
    asked: list[str]


def _data(count: int) -> Data:
    """Words of two to five syllables; the asked ones are misspelt by up to one letter."""
    pick = random.Random(count)
    vocabulary = sorted(
        {"".join(pick.choices(SYLLABLES, k=pick.randint(2, 5))) for _ in range(count)}
    )
    asked = []
    for word in pick.choices(vocabulary, k=20):
        place = pick.randrange(len(word))
        asked.append(word[:place] + pick.choice(["", "a", "e", word[place]]) + word[place + 1 :])
    return Data(vocabulary, asked)


def _scan(data: Data) -> list[list[str]]:
    return [baseline.find(data.vocabulary, word) for word in data.asked]


def _build_and_find(data: Data) -> list[list[str]]:
    vocabulary = FuzzyVocabulary(data.vocabulary)
    return [vocabulary.find(word) for word in data.asked]


def _find(ready: Ready) -> list[list[str]]:
    return [ready.vocabulary.find(word) for word in ready.asked]


SUITE = Suite(
    technique="indexing.deletion_index",
    variants=(
        Variant("scan", _scan),
        Variant("index, built each time", _build_and_find),
        Variant(
            "index, kept",
            _find,
            setup=lambda data: Ready(FuzzyVocabulary(data.vocabulary), data.asked),
        ),
    ),
    datasets={
        "small": partial(_data, 1_000),
        "medium": partial(_data, 10_000),
        "large": partial(_data, 30_000),
    },
    observe=lambda found: {"words_found": sum(map(len, found))},
    notes="twenty lookups a run",
)
