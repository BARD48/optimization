"""Bursts of queries for a server of fixed capacity, with n connections and with up to 2n."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from experiments.database.larger_pool import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakeServer, SharedServer

PROCESSORS = 4
#: One simulated second stands for a millisecond: timers far apart fire in the right order.
SECOND = 1000


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    seconds: float
    waited: float
    worked: float
    at_a_time: int
    opened: int


def _bursts(make: Callable[..., Any]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        pick, clock = random.Random(count), asyncio.get_running_loop().time
        server = SharedServer(PROCESSORS, slice_seconds=10, switch_seconds=0.2)
        connections = FakeServer(connect_seconds=20)
        pool = make(connections.connect, FakeConnection.close, PROCESSORS, clock=clock)
        started = clock()

        async def query(number: int, seconds: float) -> int:
            await asyncio.sleep(number // 40 * SECOND)  # a burst of 40 each second
            async with pool.lease():
                await server.run(seconds)
            return number * 3

        answers = await asyncio.gather(
            *(query(number, pick.uniform(20, 180)) for number in range(count))
        )
        seconds = (clock() - started) / SECOND
        await pool.aclose()
        return Outcome(
            answers,
            seconds,
            pool.waited / SECOND,
            server.worked / SECOND,
            server.peak,
            connections.opened,
        )

    return lambda count: run_virtual(work(count))


def _observe(outcome: Outcome) -> dict[str, float]:
    return {
        "simulated_s": round(outcome.seconds, 2),
        "queries_per_s": round(len(outcome.answers) / outcome.seconds, 1),
        "waited_in_pool_s": round(outcome.waited, 1),
        "server_work_s": round(outcome.worked, 2),
        "statements_at_a_time": outcome.at_a_time,
        "opened": outcome.opened,
    }


SUITE = Suite(
    technique="database.larger_pool",
    variants=(
        Variant("n connections", _bursts(baseline.FixedPool)),
        Variant("up to 2n", _bursts(optimized.OverflowPool)),
    ),
    datasets={"small": lambda: 80, "medium": lambda: 240, "large": lambda: 800},
    equivalent=lambda a, b: a.answers == b.answers,
    observe=_observe,
    time_is_secondary=True,
    notes="simulated: the server has as many processors as n, and a switch costs a little",
)
