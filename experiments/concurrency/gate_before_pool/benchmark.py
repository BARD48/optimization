"""Bursts of queries for five connections, with and without a gate in front of the pool."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from experiments.concurrency.gate_before_pool import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual

CONNECTIONS = 5


@dataclass(frozen=True)
class Outcome:
    rows: list[int]
    gate_wait: float
    pool_wait: float
    seconds: float


def _queries(make: Callable[[asyncio.Queue[int]], Any]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        pick, now = random.Random(count), asyncio.get_running_loop().time
        connections: asyncio.Queue[int] = asyncio.Queue()
        for number in range(CONNECTIONS):
            connections.put_nowait(number)
        pool = make(connections)
        started = now()

        async def query(number: int, seconds: float) -> int:
            await asyncio.sleep(number // 20)  # a burst of 20 each second
            async with pool.lease():
                await asyncio.sleep(seconds)
            return number * 3

        rows = await asyncio.gather(
            *(query(number, pick.uniform(0.1, 0.4)) for number in range(count))
        )
        return Outcome(rows, pool.waits.gate, pool.waits.pool, now() - started)

    return lambda count: run_virtual(work(count))


def _gated(connections: asyncio.Queue[int]) -> Any:
    return optimized.GatedPool(
        connections.get,
        connections.put_nowait,
        places=CONNECTIONS,
        clock=asyncio.get_running_loop().time,
    )


def _plain(connections: asyncio.Queue[int]) -> Any:
    clock = asyncio.get_running_loop().time
    return baseline.PlainPool(connections.get, connections.put_nowait, clock=clock)


SUITE = Suite(
    technique="concurrency.gate_before_pool",
    variants=(
        Variant("wait in the pool", _queries(_plain)),
        Variant("gate, then pool", _queries(_gated)),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 1000, "large": lambda: 4000},
    equivalent=lambda expected, result: expected.rows == result.rows,
    observe=lambda outcome: {
        "gate_wait_s": outcome.gate_wait,
        "pool_wait_s": outcome.pool_wait,
        "total_wait_s": outcome.gate_wait + outcome.pool_wait,
        "simulated_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="the waits of all queries added up, in simulated time",
)
