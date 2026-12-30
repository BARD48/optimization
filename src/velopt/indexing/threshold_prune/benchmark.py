"""Titles scored by shared words, shared beginnings and a slow character comparison."""

from __future__ import annotations

import random
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.threshold_prune import baseline, optimized
from velopt.indexing.threshold_prune.optimized import ScorePart


class Data(NamedTuple):
    query: str
    titles: list[str]


class Found(NamedTuple):
    titles: Sequence[tuple[str, float]]
    comparisons: int


class Parts:
    """The parts of the score for one query, with a count of the expensive calls."""

    def __init__(self, query: str) -> None:
        self.query = query
        self.words = frozenset(query.split())
        self.comparisons = 0

    def shared(self, title: str) -> float:
        return 5.0 * len(self.words & set(title.split())) / len(self.words)

    def begins_alike(self, title: str) -> float:
        return 1.0 if title[:3] == self.query[:3] else 0.0

    def alike(self, title: str) -> float:
        self.comparisons += 1
        return 4.0 * SequenceMatcher(None, title, self.query, autojunk=False).ratio()

    def all(self) -> list[ScorePart[str]]:
        return [
            ScorePart("shared words", 5.0, self.shared),
            ScorePart("beginning", 1.0, self.begins_alike),
            ScorePart("similarity", 4.0, self.alike),
        ]


def _data(count: int) -> Data:
    pick = random.Random(count)
    pool = words(count * 5, seed=count)
    titles = [" ".join(pick.choices(pool, k=pick.randint(3, 8))) for _ in range(count)]
    query = " ".join(sorted(titles[count // 2].split(), key=len)[-3:])
    titles[::50] = [f"{query} {title}" for title in titles[::50]]
    return Data(query, titles)


def _full(data: Data) -> Found:
    parts = Parts(data.query)
    return Found(baseline.score_above(data.titles, parts.all(), 5.5), parts.comparisons)


def _pruned(data: Data) -> Found:
    parts = Parts(data.query)
    return Found(optimized.score_above(data.titles, parts.all(), 5.5), parts.comparisons)


SUITE = Suite(
    technique="indexing.threshold_prune",
    variants=(Variant("full score", _full), Variant("stop below the threshold", _pruned)),
    datasets={
        "small": lambda: _data(200),
        "medium": lambda: _data(1_000),
        "large": lambda: _data(3_000),
    },
    equivalent=lambda expected, result: expected.titles == result.titles,
    observe=lambda found: {"slow_comparisons": found.comparisons},
    notes="threshold 5.5 of at most 10; the slow part can add 4",
)
