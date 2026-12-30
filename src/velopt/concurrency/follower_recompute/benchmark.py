"""Groups of equal requests, in some of which the first one gives up while it computes."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.follower_recompute import baseline, optimized

CALLERS = 8


@dataclass(frozen=True)
class Outcome:
    #: Each caller's value, or ``None`` if it was cancelled.
    values: list[int | None]
    computations: int
    #: Callers that nobody cancelled and that still got nothing.
    let_down: int


Decorator = Callable[[Callable[..., Awaitable[int]]], Callable[..., Awaitable[int]]]


def _ask(decorator: Decorator | None) -> Callable[[int], Outcome]:
    async def work(groups: int) -> Outcome:
        computations = 0

        async def compute(key: int) -> int:
            nonlocal computations
            computations += 1
            await asyncio.sleep(1)
            return key * key

        ask = decorator(compute) if decorator else compute
        tasks = [
            asyncio.ensure_future(ask(group)) for group in range(groups) for _ in range(CALLERS)
        ]
        await asyncio.sleep(0.5)
        gone = set(range(0, len(tasks), CALLERS * 4))  # the first of every fourth group
        for number in gone:
            tasks[number].cancel()
        await asyncio.wait(tasks)
        values = [None if task.cancelled() else task.result() for task in tasks]
        let_down = sum(value is None for value in values) - len(gone)
        return Outcome(values, computations, let_down)

    return lambda groups: run_virtual(work(groups))


def no_worse(expected: Outcome, result: Outcome) -> bool:
    """Every value that the reference delivered is there and equal."""
    return len(expected.values) == len(result.values) and all(
        before is None or before == after
        for before, after in zip(expected.values, result.values, strict=True)
    )


SUITE = Suite(
    technique="concurrency.follower_recompute",
    variants=(
        Variant("shared await", _ask(baseline.shared_await)),
        Variant("everybody computes", _ask(None)),
        Variant("guarded", _ask(optimized.guarded_shared)),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 400, "large": lambda: 1000},
    equivalent=no_worse,
    observe=lambda outcome: {
        "computations": outcome.computations,
        "let_down": outcome.let_down,
    },
    time_is_secondary=True,
    notes="groups of 8 equal requests; in every fourth group the first one is cancelled",
)
