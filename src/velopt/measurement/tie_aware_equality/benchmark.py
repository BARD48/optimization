"""Rankings of a rewritten query: some are right, some only look wrong, some are wrong."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.tie_aware_equality.baseline import equal_lists
from velopt.measurement.tie_aware_equality.optimized import Row, same_ranking

LIMIT = 30


@dataclass(frozen=True)
class Pair:
    expected: list[Row]
    actual: list[Row]
    kind: str  #: "no ties", "ties" or "wrong"


@dataclass(frozen=True)
class Verdicts:
    agreed: tuple[bool, ...]  #: on pairs without ties and on wrong ones
    false_alarms: int
    tied: int


def _pair(pick: random.Random, kind: str) -> Pair:
    distinct = 1000 if kind == "no ties" else 8
    scores = sorted((pick.randrange(distinct) / distinct for _ in range(60)), reverse=True)
    if kind == "no ties":
        scores = [1 - n / 100 for n in range(60)]
    expected: list[Row] = [(f"d{n}", score) for n, score in enumerate(scores)]
    order = sorted(expected, key=lambda row: (-row[1], pick.random()))
    actual = order[:LIMIT]
    if kind == "wrong":
        at = pick.randrange(LIMIT)
        actual[at] = ("intruder", actual[at][1])
    return Pair(expected, actual, kind)


def make_pairs(count: int, seed: int = 1) -> list[Pair]:
    pick = random.Random(seed)
    return [_pair(pick, ("no ties", "ties", "wrong")[number % 3]) for number in range(count)]


def _all(same: Callable[[Pair], bool]) -> Callable[[list[Pair]], Verdicts]:
    def run(pairs: list[Pair]) -> Verdicts:
        said = [(pair.kind, same(pair)) for pair in pairs]
        tied = [verdict for kind, verdict in said if kind == "ties"]
        return Verdicts(
            tuple(verdict for kind, verdict in said if kind != "ties"),
            tied.count(False),
            len(tied),
        )

    return run


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    return {"false_alarms": verdicts.false_alarms, "right_rankings_with_ties": verdicts.tied}


SUITE = Suite(
    technique="measurement.tie_aware_equality",
    variants=(
        Variant("equal lists", _all(lambda p: equal_lists(p.expected, p.actual, limit=LIMIT))),
        Variant("groups", _all(lambda p: same_ranking(p.expected, p.actual, limit=LIMIT).same)),
    ),
    datasets={
        "small": lambda: make_pairs(300),
        "medium": lambda: make_pairs(3_000),
        "large": lambda: make_pairs(9_000),
    },
    equivalent=lambda a, b: a.agreed == b.agreed,
    observe=_facts,
    time_is_secondary=True,
    notes="both must accept rankings without ties and refuse wrong ones",
)
