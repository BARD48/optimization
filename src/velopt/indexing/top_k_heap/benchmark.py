"""The best twenty of a stream of scored rows, with many equal scores."""

from __future__ import annotations

import random
from collections.abc import Iterator
from functools import partial
from operator import itemgetter

from velopt.bench import Suite, Variant
from velopt.indexing.top_k_heap import baseline, optimized

Row = tuple[int, float]
SCORE = itemgetter(1)


def _rows(count: int) -> list[float]:
    pick = random.Random(count)
    return [round(pick.random(), 3) for _ in range(count)]


def _stream(scores: list[float]) -> Iterator[Row]:
    """Rows as they come from a cursor or a file: they exist only while somebody holds them."""
    return enumerate(scores)


def _sort(k: int, scores: list[float]) -> list[Row]:
    return baseline.top_k(_stream(scores), k, key=SCORE, reverse=True)


def _heap(k: int, scores: list[float]) -> list[Row]:
    return optimized.top_k(_stream(scores), k, key=SCORE, reverse=True)


SUITE = Suite(
    technique="indexing.top_k_heap",
    variants=(Variant("sort all", partial(_sort, 20)), Variant("heap of k", partial(_heap, 20))),
    datasets={
        "small": partial(_rows, 10_000),
        "medium": partial(_rows, 100_000),
        "large": partial(_rows, 400_000),
    },
    notes="k = 20; look at the peak of Python's memory as well as at the time",
)
