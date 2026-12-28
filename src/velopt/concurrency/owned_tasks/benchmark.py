"""Start many jobs nobody awaits, some failing and some endless, and see what becomes of them."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.owned_tasks import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    finished: list[int]
    reported: int
    left_behind: int


def _jobs(owner_type: Callable[..., Any]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        finished: list[int] = []
        reported = 0

        def on_error(*_: object) -> None:
            nonlocal reported
            reported += 1

        async def job(number: int) -> None:
            await asyncio.sleep(0.01 * (number % 5))
            if number % 10 == 9:
                raise ValueError(number)
            if number % 10 == 8:
                await asyncio.Event().wait()
            finished.append(number)

        # What nobody looked at ends here, much later and only if the loop still runs.
        asyncio.get_running_loop().set_exception_handler(lambda *_: None)
        async with owner_type(limit=count, on_error=on_error) as owner:
            for number in range(count):
                owner.start(job(number))
            await asyncio.sleep(1)
        left = len(asyncio.all_tasks()) - 1
        return Outcome(sorted(finished), reported, left)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.owned_tasks",
    variants=(
        Variant("create and forget", _jobs(baseline.TaskOwner)),
        Variant("task owner", _jobs(optimized.TaskOwner)),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 2000, "large": lambda: 10000},
    equivalent=lambda expected, result: expected.finished == result.finished,
    observe=lambda outcome: {
        "finished": len(outcome.finished),
        "errors_reported": outcome.reported,
        "left_behind": outcome.left_behind,
    },
    time_is_secondary=True,
    notes="one job in ten fails and one in ten never ends; the waiting is simulated",
)
