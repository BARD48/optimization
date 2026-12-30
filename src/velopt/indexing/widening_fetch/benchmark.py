"""Ranked rows behind a cursor and three filters: one lax, one strict, one very strict."""

from __future__ import annotations

import random
from bisect import bisect_right
from collections.abc import Callable
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.widening_fetch import baseline
from velopt.indexing.widening_fetch.optimized import Matching, first_k_matching

K = 10


class Row(NamedTuple):
    rank: tuple[float, int]  #: (-score, id): a total order, also among equal scores
    group: int
    payload: str


Cursor = tuple[float, int]


class Source:
    """Rows in rank order. Like a database, it makes a row only when it is fetched."""

    def __init__(self, count: int) -> None:
        pick = random.Random(count)
        self.ranks = sorted((-round(pick.random(), 2), number) for number in range(count))

    def fetch(self, after: Cursor | None, limit: int) -> tuple[list[Row], Cursor | None]:
        start = 0 if after is None else bisect_right(self.ranks, after)
        chosen = self.ranks[start : start + limit]
        rows = [Row(rank, rank[1] * 7919 % 1000, f"row {rank[1]}") for rank in chosen]
        return rows, chosen[-1] if start + limit < len(self.ranks) else None


FILTERS: tuple[Callable[[Row], bool], ...] = (
    lambda row: row.group < 500,
    lambda row: row.group < 50,
    lambda row: row.group < 5,
)


def _run(search: Callable[..., Matching[Row]], source: Source) -> list[Matching[Row]]:
    return [search(source.fetch, keep, K) for keep in FILTERS]


def _right_as_far_as_it_goes(expected: list[Matching[Row]], result: list[Matching[Row]]) -> bool:
    """All items are the same, or, if a search says it was capped, the first ones are."""
    return all(
        found.items == full.items[: len(found.items)]
        and (len(found.items) == len(full.items) or found.ending == "capped")
        for full, found in zip(expected, result, strict=True)
    )


def _facts(found: list[Matching[Any]]) -> dict[str, float]:
    return {
        "rows_fetched": sum(one.fetched for one in found),
        "fetches": sum(one.fetches for one in found),
        "items_missing": sum(K - len(one.items) for one in found),
    }


SUITE = Suite(
    technique="indexing.widening_fetch",
    variants=(
        Variant("filter everything", partial(_run, baseline.filter_everything)),
        Variant("three times k", partial(_run, baseline.fixed_overfetch)),
        Variant("widening", partial(_run, first_k_matching)),
    ),
    datasets={
        "small": partial(Source, 3_000),
        "medium": partial(Source, 15_000),
        "large": partial(Source, 40_000),
    },
    equivalent=_right_as_far_as_it_goes,
    observe=_facts,
    time_is_secondary=True,
    notes="ten items for each of three filters; look at the rows fetched and the items missing",
)
