"""Somebody types into search boxes faster than the search answers."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.latest_only import baseline, optimized

STEPS = 5


@dataclass(frozen=True)
class Outcome:
    submitted: int
    #: How many boxes show the answer to the last thing that was typed into them.
    right: int
    boxes: int
    work_steps: int
    published: int


def _type(make: Callable[..., Any]) -> Callable[[int], Outcome]:
    async def work(boxes: int) -> Outcome:
        pick = random.Random(boxes)
        submitted = right = steps = published = 0

        async def search(text: str, seconds: float) -> str:
            nonlocal steps
            for _ in range(STEPS):
                steps += 1
                await asyncio.sleep(seconds / STEPS)
            return text.upper()

        for _ in range(boxes):
            shown: list[str] = []
            async with make(shown.append) as latest:
                for length in range(1, 9):
                    latest.submit(search, "optimize"[:length], pick.uniform(0.2, 2.0))
                    submitted += 1
                    await asyncio.sleep(pick.uniform(0.05, 0.3))
                await latest.settled()
            right += shown[-1] == "OPTIMIZE"
            published += len(shown)
        return Outcome(submitted, right, boxes, steps, published)

    return lambda boxes: run_virtual(work(boxes))


def as_good(expected: Outcome, result: Outcome) -> bool:
    """The same keys were typed, and no box is further from the right answer than before."""
    return expected.submitted == result.submitted and expected.right <= result.right


SUITE = Suite(
    technique="concurrency.latest_only",
    variants=(
        Variant("run all", _type(baseline.RunAll)),
        Variant("latest only", _type(optimized.LatestOnly)),
    ),
    datasets={"small": lambda: 8, "medium": lambda: 40, "large": lambda: 150},
    equivalent=as_good,
    observe=lambda outcome: {
        "right_at_the_end": outcome.right / outcome.boxes,
        "work_steps": outcome.work_steps,
        "published": outcome.published,
    },
    notes="right_at_the_end is the share of boxes that end with the answer to their last text",
)
