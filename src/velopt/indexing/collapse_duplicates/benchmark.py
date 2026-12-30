"""Ranked passages from documents that were stored in several versions."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.indexing.collapse_duplicates.baseline import first_k
from velopt.indexing.collapse_duplicates.optimized import distinct_first_k

K = 20


class Passage(NamedTuple):
    source: str
    content: str


class Outcome(NamedTuple):
    texts: list[list[str]]  # for each query, the different texts in their order
    places: int
    sources: int


def make(queries: int, candidates: int, seed: int = 1) -> list[list[Passage]]:
    """One text in three has copies, which have the same score and stand next to it."""
    pick = random.Random(seed)
    parts = text(candidates * 60, seed).split(". ")
    contents = [". ".join(parts[n : n + 6]) for n in range(0, len(parts), 6)]
    lists = []
    for query in range(queries):
        ranked: list[Passage] = []
        for number in pick.sample(range(len(contents)), min(candidates, len(contents))):
            copies = pick.choice((1, 1, 1, 1, 3, 6))
            for copy in range(copies):
                spaced = contents[number].replace(" ", "  ", copy)
                ranked.append(Passage(f"file {query}-{number}-{copy}", spaced))
        lists.append(ranked[:candidates])
    return lists


def _with(choose: Callable[..., Any]) -> Callable[[list[list[Passage]]], Outcome]:
    def run(lists: list[list[Passage]]) -> Outcome:
        texts, places, sources = [], 0, 0
        for ranked in lists:
            chosen = choose(ranked, K, text=lambda passage: passage.content)
            places += len(chosen)
            sources += sum(len(one.copies) for one in chosen)
            plain = [" ".join(one.item.content.split()) for one in chosen]
            texts.append(list(dict.fromkeys(plain)))
        return Outcome(texts, places, sources)

    return run


def _begins_the_same(expected: Outcome, result: Outcome) -> bool:
    """The different texts of the usual k come first, and further ones may follow."""
    return all(
        longer[: len(usual)] == usual
        for usual, longer in zip(expected.texts, result.texts, strict=True)
    )


SUITE = Suite(
    technique="indexing.collapse_duplicates",
    variants=(
        Variant("best k", _with(first_k)),
        Variant("k different texts", _with(distinct_first_k)),
    ),
    datasets={
        "small": lambda: make(5, 100),
        "medium": lambda: make(50, 200),
        "large": lambda: make(100, 400),
    },
    equivalent=_begins_the_same,
    observe=lambda outcome: {
        "places_used": outcome.places,
        "different_texts": sum(map(len, outcome.texts)),
        "sources_known": outcome.sources,
    },
    time_is_secondary=True,
    notes="places without a different text are wasted in the expensive stage that follows",
)
