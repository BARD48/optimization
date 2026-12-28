"""Searches by members of many teams; one item in thirty belongs to a single team."""

from __future__ import annotations

import random
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.partitioned_search import baseline
from velopt.indexing.partitioned_search.optimized import PartitionedIndex

TEAMS = 20


class Data(NamedTuple):
    items: list[tuple[int, list[str], list[str] | None]]
    searches: list[tuple[list[str], int, str]]


class Ready(NamedTuple):
    index: Any
    searches: list[tuple[list[str], int, str]]


def _data(count: int) -> Data:
    """Items of twenty words; a restricted item is readable by the members of one team."""
    pick = random.Random(count)
    pool = words(count * 20, seed=count)
    items = [
        (
            number,
            pool[number * 20 : number * 20 + 20],
            [f"member-{pick.randrange(TEAMS)}"] if pick.random() < 1 / 30 else None,
        )
        for number in range(count)
    ]
    searches = [
        (pick.choices(pool, k=3), 10, f"member-{pick.randrange(TEAMS + 5)}") for _ in range(10)
    ]
    return Data(items, searches)


def _build(index: Any, data: Data) -> Ready:
    for item in data.items:
        index.put(*item)
    return Ready(index, data.searches)


def _rank_then_filter(ready: Ready) -> list[list[tuple[int, float]]]:
    return [ready.index.search(*search) for search in ready.searches]


def _parts(ready: Ready) -> list[list[tuple[int, float]]]:
    return [ready.index.search(*search).hits for search in ready.searches]


SUITE = Suite(
    technique="indexing.partitioned_search",
    variants=(
        Variant(
            "rank all, then filter",
            _rank_then_filter,
            setup=lambda data: _build(baseline.FilteredRanking(), data),
        ),
        Variant(
            "common part and own items",
            _parts,
            setup=lambda data: _build(PartitionedIndex(), data),
        ),
    ),
    datasets={
        "small": partial(_data, 1_000),
        "medium": partial(_data, 5_000),
        "large": partial(_data, 20_000),
    },
    notes="ten searches a run, the best ten hits each; both indexes are built beforehand",
)
