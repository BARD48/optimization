"""A seeded judge with a taste for the first place, on pairs of known quality."""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.swapped_judgement import baseline, optimized

#: The second output must be better by more than this to beat the first.
BIAS = 0.25
#: Above this difference in quality any judge here gets it right.
CLEAR = 0.3


@dataclass(frozen=True)
class Judged:
    clear: tuple[str, ...]
    wrong_wins: int


def pairs(count: int, seed: int = 1) -> list[tuple[float, float]]:
    pick = random.Random(seed)
    return [(pick.random(), pick.random()) for _ in range(count)]


def biased(left: float, right: float) -> str:
    return "second" if right - left > BIAS else "first"


def _score(data: list[tuple[float, float]], winners: list[str]) -> Judged:
    clear = tuple(w for (a, b), w in zip(data, winners, strict=True) if abs(a - b) > CLEAR)
    wrong = sum(
        (w == "a" and a < b) or (w == "b" and b < a)
        for (a, b), w in zip(data, winners, strict=True)
    )
    return Judged(clear, wrong)


def _once(data: list[tuple[float, float]]) -> Judged:
    return _score(data, baseline.judge_once(data, biased))


def _swapped(data: list[tuple[float, float]]) -> Judged:
    tally = optimized.judge_pairs(data, biased)
    return _score(data, [verdict.winner for verdict in tally.verdicts])


SUITE = Suite(
    technique="measurement.swapped_judgement",
    variants=(Variant("judged once", _once), Variant("swapped", _swapped)),
    datasets={
        "small": lambda: pairs(1_000),
        "medium": lambda: pairs(10_000),
        "large": lambda: pairs(100_000),
    },
    equivalent=lambda a, b: a.clear == b.clear,
    observe=lambda judged: {"wrong_wins": judged.wrong_wins},
    time_is_secondary=True,
    notes="equal on clearly different pairs; wrong_wins: the worse output declared the winner",
)
