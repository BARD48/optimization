"""Questions with several wordings each, split twice: at first, and after some were added."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.split_by_root.baseline import random_split
from velopt.measurement.split_by_root.optimized import assign_split, split_leaks


@dataclass(frozen=True)
class Cases:
    first: list[str]  #: ids such as "q17/3": the third wording of question 17
    added: list[str]


@dataclass(frozen=True)
class Outcome:
    cases: tuple[str, ...]
    leaks: int
    moved: int
    tested_pct: float


def make_cases(roots: int, seed: int = 1) -> Cases:
    pick = random.Random(seed)
    cases = [f"q{root}/{n}" for root in range(roots) for n in range(pick.randint(1, 6))]
    return Cases(cases, [f"q{roots + n}/0" for n in range(roots // 10)])


def _root(case: str) -> str:
    return case.partition("/")[0]


def _by_root(cases: Sequence[str]) -> dict[str, str]:
    return {case: assign_split(_root(case)) for case in cases}


def _twice(split: Callable[[Sequence[str]], dict[str, str]]) -> Callable[[Cases], Outcome]:
    def run(cases: Cases) -> Outcome:
        before = split(cases.first)
        after = split([*cases.first, *cases.added])
        return Outcome(
            tuple(sorted(after)),
            len(split_leaks((_root(case), name) for case, name in after.items())),
            sum(after[case] != name for case, name in before.items()),
            100 * sum(name == "test" for name in after.values()) / len(after),
        )

    return run


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "questions_on_both_sides": outcome.leaks,
        "cases_that_moved": outcome.moved,
        "test_pct": round(outcome.tested_pct, 1),
    }


SUITE = Suite(
    technique="measurement.split_by_root",
    variants=(Variant("random split", _twice(random_split)), Variant("by root", _twice(_by_root))),
    datasets={
        "small": lambda: make_cases(1_000),
        "medium": lambda: make_cases(10_000),
        "large": lambda: make_cases(20_000),
    },
    equivalent=lambda a, b: a.cases == b.cases and abs(a.tested_pct - b.tested_pct) < 5,
    observe=_facts,
    time_is_secondary=True,
    notes="both must place every case once and test about a fifth of them",
)
