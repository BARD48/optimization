"""Stop many tasks that clean up in several steps, and count the cleanups that got to their end."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.cancel_once import baseline, optimized
from velopt.concurrency.cancel_once.optimized import Stopped


@dataclass(frozen=True)
class Outcome:
    ended: int
    cleaned_up: int
    cancels: int


def _stop_all(stop: Callable[..., Awaitable[Stopped]]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        cleaned = 0

        async def worker(steps: int) -> None:
            nonlocal cleaned
            try:
                await asyncio.Event().wait()
            finally:
                for _ in range(steps):
                    await asyncio.sleep(0.03)
                cleaned += 1

        tasks: list[asyncio.Task[Any]] = [
            asyncio.create_task(worker(1 + number % 4)) for number in range(count)
        ]
        await asyncio.sleep(0)
        results = await asyncio.gather(*(stop(task) for task in tasks))
        return Outcome(
            sum(result.ended for result in results),
            cleaned,
            sum(result.cancels for result in results),
        )

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.cancel_once",
    variants=(
        Variant("cancel in a loop", _stop_all(baseline.stop_task)),
        Variant("cancel once", _stop_all(optimized.stop_task)),
    ),
    datasets={"small": lambda: 50, "medium": lambda: 500, "large": lambda: 3000},
    equivalent=lambda expected, result: expected.ended == result.ended,
    observe=lambda outcome: {"cleaned_up": outcome.cleaned_up, "cancels": outcome.cancels},
    time_is_secondary=True,
    notes="cleanups take 1 to 4 steps in simulated time; every task ends both ways, "
    "cleaned_up says how many finished their cleanup",
)
