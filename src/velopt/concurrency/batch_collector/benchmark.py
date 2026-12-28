"""Lookups from many requests against a store that takes 5 ms a call and 0.05 ms an item."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.batch_collector import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    values: list[int | None]
    calls: int
    seconds: float


def _look_up(make: Callable[[Callable[..., Any]], Any]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        pick, now = random.Random(count), asyncio.get_running_loop().time
        connections, calls = asyncio.Semaphore(4), 0
        started = now()

        async def fetch(keys: list[int]) -> list[int | BaseException]:
            nonlocal calls
            async with connections:
                calls += 1
                await asyncio.sleep(0.005 + 0.00005 * len(keys))
            return [KeyError(key) if key % 50 == 0 else key * 11 for key in keys]

        async def request(collector: Any, key: int, delay: float) -> int | None:
            await asyncio.sleep(delay)
            try:
                value: int = await collector.get(key)
            except KeyError:
                return None
            return value

        async with make(fetch) as collector:
            values = await asyncio.gather(
                *(
                    request(collector, pick.randrange(10_000), pick.random() * count / 2000)
                    for _ in range(count)
                )
            )
        return Outcome(values, calls, now() - started)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.batch_collector",
    variants=(
        Variant("a call per item", _look_up(baseline.CallEach)),
        Variant(
            "collected",
            _look_up(lambda fetch: optimized.BatchCollector(fetch, max_items=100, window=0.005)),
        ),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 3000, "large": lambda: 6000},
    equivalent=lambda expected, result: expected.values == result.values,
    observe=lambda outcome: {"calls": outcome.calls, "simulated_s": outcome.seconds},
    time_is_secondary=True,
    notes="2,000 lookups arrive in a simulated second and share 4 connections; "
    "one key in fifty is missing",
)
