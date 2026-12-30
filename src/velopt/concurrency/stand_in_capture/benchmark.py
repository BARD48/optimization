"""Units that arrive while the heavy processor loads, in virtual time."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.stand_in_capture import baseline, optimized

LIGHT_SECONDS = 0.4
HEAVY_SECONDS = 0.1


@dataclass(frozen=True)
class Arrivals:
    units: int
    gap: float
    load: float


@dataclass(frozen=True)
class Outcome:
    units: list[int]
    waits: list[float]
    light: int


def _run(make: Callable[..., Any]) -> Callable[[Arrivals], Outcome]:
    async def main(arrivals: Arrivals) -> Outcome:
        loop = asyncio.get_running_loop()
        processed: list[int] = []
        waits: list[float] = []

        async def light(unit: int) -> int:
            await asyncio.sleep(LIGHT_SECONDS)
            processed.append(unit)
            return unit

        async def heavy(unit: int) -> int:
            await asyncio.sleep(HEAVY_SECONDS)
            processed.append(unit)
            return unit

        async def load() -> Callable[[int], Awaitable[int]]:
            await asyncio.sleep(arrivals.load)
            return heavy

        by_light = 0
        async with make(light, load) as capture:
            futures = []
            for unit in range(arrivals.units):
                arrived = loop.time()
                future = capture.put(unit)
                future.add_done_callback(lambda _, at=arrived: waits.append(loop.time() - at))
                futures.append(future)
                await asyncio.sleep(arrivals.gap)
            for result in await asyncio.gather(*futures):
                by_light += not result.heavy
        return Outcome(processed, waits, by_light)

    return lambda arrivals: run_virtual(main(arrivals))


SUITE = Suite(
    technique="concurrency.stand_in_capture",
    variants=(
        Variant("wait for loading", _run(lambda light, load: baseline.LoadThenProcess(load))),
        Variant(
            "light stand-in",
            _run(lambda light, load: optimized.StandInCapture(light, load, capacity=10_000)),
        ),
    ),
    datasets={
        "small": lambda: Arrivals(units=20, gap=0.5, load=8.0),
        "medium": lambda: Arrivals(units=200, gap=0.5, load=30.0),
        "large": lambda: Arrivals(units=2000, gap=0.5, load=60.0),
        "loads at once": lambda: Arrivals(units=20, gap=0.5, load=0.05),
    },
    equivalent=lambda expected, result: expected.units == result.units,
    observe=lambda outcome: {
        "first_result_s": outcome.waits[0],
        "mean_wait_s": sum(outcome.waits) / len(outcome.waits),
        "light_results": outcome.light,
    },
    time_is_secondary=True,
    notes="virtual seconds from the arrival of a unit to its result; light results are rougher",
)
