"""Queries whose answer is sometimes only the first hit of a light source."""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.indexing.guaranteed_share_per_source import merge_with_floor
from velopt.indexing.guaranteed_share_per_source.baseline import weighted_merge

WEIGHTS = {"text": 1.0, "vectors": 1.0, "titles": 0.3}
SIZE = 20
Query = tuple[dict[str, list[int]], int]


@dataclass(frozen=True)
class Outcome:
    found: list[bool]


def _queries(number: int) -> list[Query]:
    pick = random.Random(11)
    made = []
    for _ in range(number):
        lists = {name: pick.sample(range(10_000), 40) for name in WEIGHTS}
        source = pick.choice(list(WEIGHTS))
        made.append((lists, lists[source][0]))
    return made


def _plain(queries: list[Query]) -> Outcome:
    return Outcome(
        [
            answer in {entry[0] for entry in weighted_merge(lists, weights=WEIGHTS, size=SIZE)}
            for lists, answer in queries
        ]
    )


def _floored(queries: list[Query]) -> Outcome:
    return Outcome(
        [
            answer in {p.item for p in merge_with_floor(lists, weights=WEIGHTS, size=SIZE)}
            for lists, answer in queries
        ]
    )


def _no_loss(expected: Outcome, result: Outcome) -> bool:
    """Every answer that the plain merge had in the pool is still there."""
    return all(new or not old for old, new in zip(expected.found, result.found, strict=True))


SUITE = Suite(
    technique="indexing.guaranteed_share_per_source",
    variants=(Variant("weighted merge", _plain), Variant("with a floor", _floored)),
    datasets={
        "small": lambda: _queries(50),
        "medium": lambda: _queries(300),
        "large": lambda: _queries(2_000),
    },
    equivalent=_no_loss,
    observe=lambda o: {"answers_in_pool": sum(o.found), "queries": len(o.found)},
    time_is_secondary=True,
    notes="each query's answer is the first hit of one source, chosen at random",
)
