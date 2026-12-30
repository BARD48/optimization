"""Runs that ask one question after another and then write a summary. Time is simulated."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.reserve_final_step.baseline import PlainBudget
from velopt.concurrency.reserve_final_step.optimized import (
    Allowance,
    BudgetSpent,
    BudgetWithReserve,
    Limit,
)

CALLS, SECONDS = 8, 12.0


@dataclass(frozen=True)
class Outcome:
    #: Notes in the summary of each run, or ``None`` if the run failed.
    summaries: list[tuple[int, ...] | None]
    partial: int


def make_runs(count: int, seed: int = 1) -> list[list[float]]:
    """How long each question of each run takes."""
    pick = random.Random(seed)
    return [[pick.uniform(0.3, 3) for _ in range(pick.randint(1, 11))] for _ in range(count)]


def _through(make: Callable[[Callable[[], float]], Any]) -> Callable[[list[list[float]]], Outcome]:
    async def one(budget: Any, questions: list[float]) -> tuple[tuple[int, ...] | None, bool]:
        notes: list[int] = []

        async def work(allowance: Allowance) -> None:
            for number, seconds in enumerate(questions):
                allowance.spend()
                await asyncio.sleep(seconds)
                notes.append(number)

        async def close(allowance: Allowance, cut_by: Limit | None) -> tuple[int, ...]:
            allowance.spend()
            await asyncio.sleep(1.0)
            return tuple(notes)

        try:
            closed = await budget.run(work, close)
        except BudgetSpent:
            return None, False
        return closed.value, closed.partial

    async def work(runs: list[list[float]]) -> Outcome:
        budget = make(asyncio.get_running_loop().time)
        ends = await asyncio.gather(*(one(budget, questions) for questions in runs))
        return Outcome([summary for summary, _ in ends], sum(partial for _, partial in ends))

    return lambda runs: run_virtual(work(runs))


def agree(expected: Outcome, result: Outcome) -> bool:
    """A run that both have finished has the same notes; a run that was cut has the first ones."""
    return len(expected.summaries) == len(result.summaries) and all(
        a is None or b is None or a[: len(b)] == b
        for a, b in zip(expected.summaries, result.summaries, strict=True)
    )


SUITE = Suite(
    technique="concurrency.reserve_final_step",
    variants=(
        Variant(
            "spend all",
            _through(lambda clock: PlainBudget(calls=CALLS, seconds=SECONDS, clock=clock)),
        ),
        Variant(
            "keep a reserve",
            _through(
                lambda clock: BudgetWithReserve(
                    calls=CALLS, seconds=SECONDS, reserve_seconds=1.5, clock=clock
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: make_runs(50),
        "medium": lambda: make_runs(500),
        "large": lambda: make_runs(3_000),
    },
    equivalent=agree,
    observe=lambda outcome: {
        "lost_runs": outcome.summaries.count(None),
        "partial_runs": outcome.partial,
        "notes_delivered": sum(len(summary or ()) for summary in outcome.summaries),
    },
    time_is_secondary=True,
    notes="every run may make 8 calls and take 12 simulated seconds, the summary included",
)
