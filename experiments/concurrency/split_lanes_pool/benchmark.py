"""Short and long jobs at moderate load, on eight shared places and on six and two."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass

from experiments.concurrency.split_lanes_pool import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual

Pool = baseline.SharedPool | optimized.SplitLanes


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    waits: dict[str, list[float]]

    def mean(self, lane: str) -> float:
        return sum(self.waits[lane]) / len(self.waits[lane])


def _jobs(make: Callable[[], Pool]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        pick, pool, now = random.Random(count), make(), asyncio.get_running_loop().time
        waits: dict[str, list[float]] = {"short": [], "long": []}

        async def job(number: int, arrives: float, lane: str, seconds: float) -> int:
            await asyncio.sleep(arrives)
            arrived = now()
            async with pool.place(lane):
                waits[lane].append(now() - arrived)
                await asyncio.sleep(seconds)
            return number * 5

        jobs, arrives = [], 0.0
        for number in range(count):
            arrives += pick.expovariate(5.0)
            lane, usual = pick.choices((("short", 0.75), ("long", 1.5)), (8, 2))[0]
            jobs.append(job(number, arrives, lane, pick.expovariate(1 / usual)))
        return Outcome(await asyncio.gather(*jobs), waits)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.split_lanes_pool",
    variants=(
        Variant("eight shared", _jobs(lambda: baseline.SharedPool(8))),
        Variant("six and two", _jobs(lambda: optimized.SplitLanes({"short": 6, "long": 2}))),
    ),
    datasets={"small": lambda: 150, "medium": lambda: 1500, "large": lambda: 3000},
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {
        "mean_wait_short_s": outcome.mean("short"),
        "mean_wait_long_s": outcome.mean("long"),
        "mean_wait_all_s": sum(map(sum, outcome.waits.values())) / len(outcome.results),
        "longest_wait_s": max(map(max, outcome.waits.values())),
    },
    time_is_secondary=True,
    notes="five jobs arrive a second and keep about 4.5 of 8 places busy; waits are simulated",
)
