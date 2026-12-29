"""Queries typed without accents over a made-up language: read the texts each time, or a map."""

from __future__ import annotations

import random
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.corpus_spelling.baseline import restore_by_scanning
from velopt.indexing.corpus_spelling.optimized import Restored, SpellingMap, fold_letters

SCOPES = ("public", "team", "private")


class Data(NamedTuple):
    documents: dict[int, tuple[str, str]]
    queries: list[str]


def make_words(count: int, seed: int) -> list[str]:
    """Words of a made-up language, many with letters that folding removes."""
    pick = random.Random(seed)
    syllables = [c + v for c in "bdklmnprstvz" for v in "aeiouåöüéøı"]
    return ["".join(pick.choices(syllables, k=pick.randint(2, 3))) for _ in range(count)]


def _data(documents: int, queries: int) -> Data:
    pick = random.Random(documents)
    pool = make_words(800, documents)
    texts = {}
    for key in range(documents):
        words = pick.choices(pool, k=40)
        # Some writers leave the accents out.
        texts[key] = (
            pick.choice(SCOPES),
            " ".join(fold_letters(word) if pick.random() < 0.05 else word for word in words),
        )
    asked = [fold_letters(" ".join(pick.sample(pool, 3))) for _ in range(queries)]
    return Data(texts, asked)


def _scanning(data: Data) -> list[Restored]:
    return [restore_by_scanning(query, data.documents, scopes=SCOPES[:2]) for query in data.queries]


def _mapped(data: Data) -> list[Restored]:
    spellings = SpellingMap()
    for key, (scope, text) in data.documents.items():
        spellings.add(key, text, scope=scope)
    return [spellings.restore(query, scopes=SCOPES[:2]) for query in data.queries]


SUITE = Suite(
    technique="indexing.corpus_spelling",
    variants=(Variant("read the texts", _scanning), Variant("map of spellings", _mapped)),
    datasets={
        "small": lambda: _data(200, 1),
        "medium": lambda: _data(500, 10),
        "large": lambda: _data(1_000, 20),
    },
    observe=lambda found: {"words_restored": sum(len(one.changed) for one in found)},
    notes="the map is built in every run; with one query (small) that does not pay",
)
