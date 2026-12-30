"""Workers that lease a resource; some are cancelled at different steps. Count the lost leases."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.shielded_acquire import baseline, optimized

Manager = Callable[..., AbstractAsyncContextManager[int]]


@dataclass(frozen=True)
class Outcome:
    finished: list[int]
    leaked: int


def _workers(manager: Manager) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        held: set[int] = set()
        finished = []

        async def worker(number: int) -> None:
            async def acquire() -> int:
                await asyncio.sleep(0)
                held.add(number)
                await asyncio.sleep(0)
                return number

            async def release(lease: int) -> None:
                await asyncio.sleep(0)
                held.discard(lease)

            async with manager(acquire, release) as lease:
                await asyncio.sleep(0)
            finished.append(lease)

        tasks = [asyncio.create_task(worker(number)) for number in range(count)]
        for step in range(8):
            for task in tasks[step::20]:  # 8 of 20 workers, each group one step later
                task.cancel()
            await asyncio.sleep(0)
        await asyncio.wait(tasks)
        return Outcome(sorted(number for number in finished if number % 20 >= 8), len(held))

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.shielded_acquire",
    variants=(
        Variant("await acquire", _workers(baseline.acquire_safely)),
        Variant("acquire safely", _workers(optimized.acquire_safely)),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1000, "large": lambda: 4000},
    equivalent=lambda expected, result: expected.finished == result.finished,
    observe=lambda outcome: {"leaked": outcome.leaked},
    time_is_secondary=True,
    notes="8 of 20 workers are cancelled; the others must finish alike. "
    "The price is two more tasks for each use",
)
