"""Jobs behind a limit that an operator raises and lowers while they run."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.hot_swap_limit import baseline, optimized

Limit = baseline.FixedLimit | optimized.SwappableLimit


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    seconds: float
    most_running: int


def _jobs(make: Callable[[int], Limit]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        pick, limit, now = random.Random(count), make(4), asyncio.get_running_loop().time
        running = most_running = 0
        started = now()

        async def job(number: int, seconds: float) -> int:
            nonlocal running, most_running
            async with limit:
                running += 1
                most_running = max(most_running, running)
                await asyncio.sleep(seconds)
                running -= 1
            return number * 7

        async def operate() -> None:
            for size in (16, 2, 32):
                await asyncio.sleep(count / 100)
                limit.resize(size)

        operator = asyncio.create_task(operate())
        results = await asyncio.gather(
            *(job(number, pick.uniform(0.5, 1.5)) for number in range(count))
        )
        await operator
        return Outcome(results, now() - started, most_running)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.hot_swap_limit",
    variants=(
        Variant("fixed until a restart", _jobs(baseline.FixedLimit)),
        Variant("changed while running", _jobs(optimized.SwappableLimit)),
    ),
    datasets={"small": lambda: 400, "medium": lambda: 2000, "large": lambda: 4000},
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {
        "simulated_s": outcome.seconds,
        "most_running": outcome.most_running,
    },
    time_is_secondary=True,
    notes="the limit starts at 4 and is set to 16, 2 and 32 on the way",
)
