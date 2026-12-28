"""Reports of very different cost and size are asked for with uneven popularity."""

from __future__ import annotations

import random
from collections.abc import Callable
from hashlib import blake2b
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.cost_aware_eviction.baseline import RecentCache
from velopt.caching.cost_aware_eviction.optimized import CostCache


class Report(NamedTuple):
    cost: int  # rounds of work
    size: int


class Trace(NamedTuple):
    reports: list[Report]
    requests: list[int]
    room: int


class Outcome(NamedTuple):
    answers: list[str]
    made: int
    cost: int


def make(reports: int, requests: int) -> Trace:
    """One report in ten costs fifty times as much. The size has nothing to do with the cost."""
    pick = random.Random(reports)
    made = [
        Report(pick.randint(500, 1_000) if pick.random() < 0.1 else pick.randint(5, 25), size)
        for size in (pick.choice((1, 1, 2, 4, 16)) for _ in range(reports))
    ]
    weights = [1 / (rank + 1) ** 0.8 for rank in range(reports)]
    asked = pick.choices(range(reports), weights, k=requests)
    return Trace(made, asked, sum(report.size for report in made) // 8)


def _build(number: int, report: Report) -> str:
    """Stands for a query or a rendering that takes ``cost`` rounds."""
    digest = b"%d" % number
    for _ in range(report.cost):
        digest = blake2b(digest, digest_size=16).digest()
    return digest.hex()


def _with(create: Callable[[int], Any]) -> Callable[[Trace], Outcome]:
    def run(trace: Trace) -> Outcome:
        cache = create(trace.room)
        answers, made, cost = [], 0, 0
        for number in trace.requests:
            answer = cache.get(number)
            if answer is None:
                report = trace.reports[number]
                answer = _build(number, report)
                made += 1
                cost += report.cost
                cache.set(number, answer, cost=report.cost, size=report.size)
            answers.append(answer)
        return Outcome(answers, made, cost)

    return run


SUITE = Suite(
    technique="caching.cost_aware_eviction",
    variants=(
        Variant("least recently used", _with(RecentCache)),
        Variant("least worthy", _with(CostCache)),
    ),
    datasets={
        "small": lambda: make(200, 600),
        "medium": lambda: make(1_000, 6_000),
        "large": lambda: make(3_000, 20_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"cost_of_misses": outcome.cost, "misses": outcome.made},
    notes="both have room for an eighth of all reports; cost_of_misses counts rounds of work",
)
