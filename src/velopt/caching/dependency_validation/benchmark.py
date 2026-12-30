"""Totals per customer over orders that change all the time, one customer at a time."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.dependency_validation import ChangeLog, DependencyCache, Reads
from velopt.caching.dependency_validation.baseline import ClearedAnswers

CUSTOMERS = 20


@dataclass(frozen=True)
class Work:
    orders: list[tuple[int, int]]  # customer, amount
    steps: list[tuple[str, int, int]]  # ask/change, customer or order, amount


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    computed: int


def work(orders: int, steps: int, seed: int = 1) -> Work:
    """Nine questions for each change."""
    pick = random.Random(seed)
    return Work(
        [(pick.randrange(CUSTOMERS), pick.randrange(100)) for _ in range(orders)],
        [
            ("change", pick.randrange(orders), pick.randrange(100))
            if step % 10 == 9
            else ("ask", pick.randrange(CUSTOMERS), 0)
            for step in range(steps)
        ],
    )


def _run(
    job: Work, ask: Callable[[int, Callable[[], int]], int], changed: Callable[[int, int], None]
) -> Outcome:
    orders, answers, computed = list(job.orders), [], 0

    def total(customer: int) -> int:
        nonlocal computed
        computed += 1
        return sum([amount for owner, amount in orders if owner == customer])

    for action, which, amount in job.steps:
        if action == "ask":
            answers.append(ask(which, partial(total, which)))
        else:
            orders[which] = (orders[which][0], amount)
            changed(which, orders[which][0])
    return Outcome(answers, computed)


def cleared(job: Work) -> Outcome:
    cache: ClearedAnswers[int] = ClearedAnswers()
    return _run(
        job,
        lambda customer, compute: cache.get("shop", customer, compute),
        lambda order, customer: cache.changed("shop"),
    )


def validated(job: Work) -> Outcome:
    log = ChangeLog()
    cache: DependencyCache[int] = DependencyCache(log)

    def ask(customer: int, compute: Callable[[], int]) -> int:
        def with_reads(reads: Reads) -> int:
            reads.topic(customer)
            return compute()

        return cache.get("shop", customer, with_reads)

    def changed(order: int, customer: int) -> Any:
        log.record("shop", order, topics=(customer,))

    return _run(job, ask, changed)


SUITE = Suite(
    technique="caching.dependency_validation",
    variants=(
        Variant("cleared at any change", cleared),
        Variant("dependencies checked", validated),
    ),
    datasets={
        "small": lambda: work(1_000, 300),
        "medium": lambda: work(3_000, 800),
        "large": lambda: work(8_000, 1_500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"computed": r.computed},
    notes="an expiry time is not among the variants, because its answers would not be equal",
)
