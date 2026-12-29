"""Patterns and exit codes against a checked split, over a suite that has grown a new folder."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.split_run_check import baseline, optimized

PARTS = {"api": "tests/api/*", "storage": "tests/storage/*", "jobs": "tests/jobs/*"}


@dataclass(frozen=True)
class Tests:
    items: tuple[str, ...]
    seconds: Mapping[str, float]


def make_tests(count: int) -> Tests:
    """One item in ten is in a folder that no pattern knows."""
    draw = random.Random(count)
    items = []
    for number in range(count):
        folder = "search" if number % 10 == 9 else list(PARTS)[number % 3]
        items.append(f"tests/{folder}/test_{number // 7}.py::test_{number}")
    slow = {item: draw.paretovariate(1.5) for item in items}
    for item in items:
        if item.startswith("tests/storage/"):
            slow[item] *= 4
    return Tests(tuple(items), slow)


@dataclass(frozen=True)
class Outcome:
    collected: int
    not_run_and_green: int
    longest_part: float


def _patterns(tests: Tests) -> Outcome:
    parts = baseline.split_by_patterns(tests.items, PARTS)
    green = baseline.all_green([0 for _ in parts])
    run = sum(len(items) for items in parts.values())
    longest = max(sum(tests.seconds[item] for item in items) for items in parts.values())
    return Outcome(len(tests.items), (len(tests.items) - run) * green, longest)


def _checked(tests: Tests) -> Outcome:
    plan = optimized.plan_split(tests.items, parts=3, durations=tests.seconds)
    reports = [optimized.PartReport(part.number, part.items) for part in plan.parts]
    check = optimized.check_split(plan, reports)
    longest = max(part.seconds for part in plan.parts)
    return Outcome(len(tests.items), len(check.not_run), longest)


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "not_run_although_green": outcome.not_run_and_green,
        "longest_part_s": round(outcome.longest_part, 1),
    }


SUITE = Suite(
    technique="measurement.split_run_check",
    variants=(Variant("patterns and exit codes", _patterns), Variant("checked split", _checked)),
    datasets={
        "small": lambda: make_tests(60),
        "medium": lambda: make_tests(600),
        "large": lambda: make_tests(6000),
    },
    equivalent=lambda a, b: a.collected == b.collected,
    observe=_facts,
    time_is_secondary=True,
    notes="not_run_although_green: tests that no part ran, in a run that looked successful",
)
