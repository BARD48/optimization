"""Jobs that call something slow between their writes, and a few short queries beside them."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator, Callable, Hashable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from experiments.database.one_connection_job import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakePool, FakeServer

#: One simulated second stands for a millisecond: timers far apart fire in the right order.
SECOND = 1000
POOL = 4


@dataclass(frozen=True)
class Outcome:
    results: list[list[int]]
    overlaps: int
    seconds: float
    at_a_time: int
    query_wait: float


def _jobs(held: bool) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        clock = asyncio.get_running_loop().time
        pool = FakePool(FakeServer(connect_seconds=20, statement_seconds=5), POOL)
        locks: dict[Hashable, asyncio.Lock] = defaultdict(asyncio.Lock)
        running: list[Hashable] = []
        overlaps = at_a_time = 0

        @asynccontextmanager
        async def locked(*connection_and_key: Any) -> AsyncIterator[None]:
            nonlocal overlaps, at_a_time
            key = connection_and_key[-1]
            async with locks[key]:
                overlaps += key in running
                running.append(key)
                at_a_time = max(at_a_time, len(running))
                try:
                    yield
                finally:
                    running.remove(key)

        async def write(connection: FakeConnection, value: int) -> int:
            return await connection.execute(value)

        def step(value: int) -> optimized.Step[FakeConnection]:
            async def slow_call() -> int:
                await asyncio.sleep(100)
                return value

            return optimized.Step(write, slow_call)

        async def short_queries() -> list[float]:
            waits = []
            for _ in range(10):
                asked = clock()
                async with pool.connection() as connection:
                    waits.append(clock() - asked)
                    await connection.execute()
                await asyncio.sleep(50)
            return waits

        run: Any = optimized.run_held_job if held else baseline.run_job
        jobs = [
            # Every tenth job has the same key as the one before.
            run(pool.connection, locked, n - (n % 10 == 9), [step(n * 10 + k) for k in range(4)])
            for n in range(count)
        ]
        started = clock()
        others = asyncio.create_task(short_queries())
        results = await asyncio.gather(*jobs)
        seconds = clock() - started
        waits = await others
        await pool.close()
        return Outcome(
            results, overlaps, seconds / SECOND, at_a_time, sum(waits) / len(waits) / SECOND
        )

    return lambda count: run_virtual(work(count))


def _observe(outcome: Outcome) -> dict[str, float]:
    return {
        "simulated_s": round(outcome.seconds, 2),
        "jobs_at_a_time": outcome.at_a_time,
        "short_query_wait_s": round(outcome.query_wait, 3),
        "overlaps": outcome.overlaps,
    }


SUITE = Suite(
    technique="database.one_connection_job",
    variants=(
        Variant("borrow per step", _jobs(held=False)),
        Variant("hold for the job", _jobs(held=True)),
    ),
    datasets={"small": lambda: 20, "medium": lambda: 100, "large": lambda: 400},
    equivalent=lambda a, b: a.results == b.results and a.overlaps == b.overlaps == 0,
    observe=_observe,
    time_is_secondary=True,
    notes=f"simulated: a pool of {POOL}, and jobs whose steps mostly wait for another service",
)
