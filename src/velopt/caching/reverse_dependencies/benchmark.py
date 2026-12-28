"""Pages made of many parts are read very often, and now and then a part changes."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.reverse_dependencies.baseline import CheckedCache
from velopt.caching.reverse_dependencies.optimized import DependentsIndex, SourceLog


class Traffic(NamedTuple):
    pages: list[list[int]]
    parts: int
    steps: list[tuple[str, int]]


class Outcome(NamedTuple):
    answers: list[int]
    computed: int
    compared: int


def make(pages: int, reads: int, parts_of_a_page: int = 25) -> Traffic:
    """One change for every two hundred reads."""
    pick = random.Random(pages)
    parts = pages * 5
    made = [pick.sample(range(parts), parts_of_a_page) for _ in range(pages)]
    steps = []
    for number in range(reads):
        steps.append(("read", min(int(pick.paretovariate(0.7)) - 1, pages - 1)))
        if number % 200 == 0:
            steps.append(("change", pick.randrange(parts)))
    return Traffic(made, parts, steps)


def _with(create: Callable[[], Any]) -> Callable[[Traffic], Outcome]:
    def run(traffic: Traffic) -> Outcome:
        cache = create()
        contents = [0] * traffic.parts
        computed = 0

        def read(page: int) -> int:
            def compute(log: SourceLog) -> int:
                nonlocal computed
                computed += 1
                total = 0
                for part in traffic.pages[page]:
                    log.on(part)
                    total = total * 31 % 1_000_003 + contents[part]
                return total

            return int(cache.get(page, compute))

        answers = []
        for action, number in traffic.steps:
            if action == "read":
                answers.append(read(number))
            else:
                contents[number] += 1
                cache.changed(number)
        return Outcome(answers, computed, getattr(cache, "checks", 0))

    return run


SUITE = Suite(
    technique="caching.reverse_dependencies",
    variants=(
        Variant("check at each hit", _with(CheckedCache)),
        Variant("drop at each change", _with(DependentsIndex)),
    ),
    datasets={
        "small": lambda: make(40, 3_000),
        "medium": lambda: make(500, 40_000),
        "large": lambda: make(2_000, 120_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "computed": outcome.computed,
        "versions_compared": outcome.compared,
    },
    notes="both keep the same pages, so both compute the same number of times",
)
