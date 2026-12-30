"""Producers whose preparation is mostly short and sometimes does not end, counted in words."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.closed_preparation import baseline, optimized
from velopt.reliability.closed_preparation.optimized import PreparationReport

BUDGET = 60  # words of preparation


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    words_produced: int
    words_of_plan_used: int
    words_read_again: int


def _plans(count: int, endless: float) -> list[int]:
    pick = random.Random(count)
    return [10_000 if pick.random() < endless else pick.randint(5, 40) for _ in range(count)]


def _run(continues: bool) -> Callable[[list[int]], Outcome]:
    async def work(plans: list[int]) -> Outcome:
        answers: list[str] = []
        produced = kept = read = 0
        for plan in plans:

            async def answer() -> AsyncIterator[str]:
                nonlocal produced
                for number in range(20):
                    produced += 1
                    yield f"w{number} "

            async def start(prepare: bool, plan: int = plan) -> AsyncIterator[str]:
                nonlocal produced
                if prepare:
                    yield "<plan>"
                    for _ in range(plan):
                        produced += 1
                        yield "p "
                    yield "</plan>"
                async for piece in answer():
                    yield piece

            async def resume(partial: str) -> AsyncIterator[str]:
                nonlocal kept, read
                kept += partial.split().count("p")
                read += len(partial.split())
                async for piece in answer():
                    yield piece

            options = {
                "opening": "<plan>",
                "closing": "</plan>",
                "phase_size": BUDGET,
                "size": lambda chunk: 1,
                "report": PreparationReport(),
            }
            items = (
                optimized.close_preparation(start, resume, **options)  # type: ignore[arg-type]
                if continues
                else baseline.start_over(start, **options)
            )
            async with aclosing(items):
                answers.append("".join([piece async for piece in items]))
        return Outcome(answers, produced, kept, read)

    return lambda plans: asyncio.run(work(plans))


SUITE = Suite(
    technique="reliability.closed_preparation",
    variants=(
        Variant("start over", _run(False)),
        Variant("close and continue", _run(True)),
    ),
    datasets={
        "small": lambda: _plans(10, 0.3),
        "medium": lambda: _plans(100, 0.2),
        "large": lambda: _plans(500, 0.2),
        "never_too_long": lambda: _plans(100, 0.0),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "words_produced": outcome.words_produced,
        "plan_words_kept": outcome.words_of_plan_used,
        "words_read_again": outcome.words_read_again,
    },
    time_is_secondary=True,
    notes="the fake answer does not depend on the preparation, so the output words are the same; "
    "what differs is whether the second call has the preparation, which it has to read",
)
