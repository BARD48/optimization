"""A burst of requests on a few slots, in virtual time: fixed effort against governed effort."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.load_dependent_effort import baseline, optimized

SLOTS, QUEUE = 4, 12
SECONDS = {"quick": 0.2, "normal": 0.5, "full": 1.2}

Chooser = baseline.FixedEffort[str] | optimized.EffortGovernor[str]


@dataclass(frozen=True)
class Outcome:
    calm: list[str]
    served: int
    refused: int
    full: int
    latencies: list[float]


async def _serve(arrivals: list[float], make: Callable[[Callable[[], float]], Chooser]) -> Outcome:
    loop = asyncio.get_running_loop()
    slots = asyncio.Semaphore(SLOTS)
    held = 0
    chooser = make(lambda: held / SLOTS)
    levels: list[str] = []
    latencies: list[float] = []
    refused = 0

    async def handle(level: str, start: float) -> None:
        nonlocal held
        async with slots:
            await asyncio.sleep(SECONDS[level])
        held -= 1
        latencies.append(loop.time() - start)

    origin = loop.time()
    async with asyncio.TaskGroup() as group:
        for at in arrivals:
            await asyncio.sleep(max(0.0, origin + at - loop.time()))
            if held >= SLOTS + QUEUE:
                refused += 1
                continue
            choice = chooser.choose("full")
            held += 1
            levels.append(choice.level)
            group.create_task(handle(choice.level, loop.time()))
    return Outcome(levels, len(levels), refused, levels.count("full"), latencies)


def _arrivals(count: int, per_second: float) -> list[float]:
    pick = random.Random(count)
    at, times = 0.0, []
    for _ in range(count):
        at += pick.expovariate(per_second)
        times.append(at)
    return times


def _governed(load: Callable[[], float]) -> Chooser:
    marks = [optimized.Mark(0.75, 0.5), optimized.Mark(1.5, 1.0)]
    return optimized.EffortGovernor(("quick", "normal", "full"), marks, load=load)


def _run(make: Callable[[Callable[[], float]], Chooser]) -> Callable[[tuple], Outcome]:
    def run(both: tuple[list[float], list[float]]) -> Outcome:
        calm, burst = both
        quiet = run_virtual(_serve(calm, make))
        busy = run_virtual(_serve(burst, make))
        return Outcome(quiet.calm, busy.served, busy.refused, busy.full, busy.latencies)

    return run


def _data(count: int) -> tuple[list[float], list[float]]:
    """A quiet period (one request at a time) and a burst above the capacity for full effort."""
    return [2.0 * number for number in range(10)], _arrivals(count, per_second=6.0)


SUITE = Suite(
    technique="concurrency.load_dependent_effort",
    variants=(
        Variant("fixed effort", _run(lambda load: baseline.FixedEffort())),
        Variant("by load", _run(_governed)),
    ),
    datasets={
        "small": lambda: _data(100),
        "medium": lambda: _data(800),
        "large": lambda: _data(4000),
    },
    equivalent=lambda expected, result: (
        expected.calm == result.calm and result.refused <= expected.refused
    ),
    observe=lambda outcome: {
        "refused": outcome.refused,
        "full_effort": outcome.full / outcome.served,
        "p95_wait_s": sorted(outcome.latencies)[int(0.95 * (len(outcome.latencies) - 1))],
    },
    time_is_secondary=True,
    notes="virtual seconds; what the lower effort costs in quality is not measured here",
)
