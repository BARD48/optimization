"""A program starts, gets bursts of requests and is quiet in between."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from experiments.database.warm_minimum import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakeServer

#: One simulated second stands for a millisecond: timers far apart fire in the right order.
SECOND = 1000
SIZE = 40
CALLERS = 6


@dataclass(frozen=True)
class Outcome:
    answers: list[list[int]]
    first_burst: float
    later_bursts: float
    idle_connection_seconds: float
    opened: int


def _bursts(make: Callable[..., Any]) -> Callable[[int], Outcome]:
    async def work(bursts: int) -> Outcome:
        clock = asyncio.get_running_loop().time
        server = FakeServer(connect_seconds=30, statement_seconds=20)
        open_time = 0.0

        async def connect() -> FakeConnection:
            nonlocal open_time
            connection = await server.connect()
            open_time -= clock()
            return connection

        async def close(connection: FakeConnection) -> None:
            nonlocal open_time
            open_time += clock()
            await connection.close()

        async def request(number: int) -> int:
            async with pool.lease() as connection:
                for _ in range(20):
                    number = await connection.execute(number)
            return number

        pool = make(connect, close, SIZE)
        await pool.start()
        answers, times = [], []
        for _ in range(bursts):
            started = clock()
            answers.append(await asyncio.gather(*(request(n) for n in range(CALLERS))))
            times.append(clock() - started)
            await asyncio.sleep(10 * SECOND)
        await pool.aclose()
        busy = server.statements * server.statement_seconds
        return Outcome(
            answers,
            times[0] / SECOND,
            sum(times[1:]) / max(1, len(times) - 1) / SECOND,
            (open_time - busy) / SECOND,
            server.opened,
        )

    return lambda bursts: run_virtual(work(bursts))


def _observe(outcome: Outcome) -> dict[str, float]:
    return {
        "first_burst_s": round(outcome.first_burst, 3),
        "later_bursts_s": round(outcome.later_bursts, 3),
        "idle_connection_s": round(outcome.idle_connection_seconds),
        "opened": outcome.opened,
    }


SUITE = Suite(
    technique="database.warm_minimum",
    variants=(
        Variant("on demand", _bursts(baseline.OnDemandPool)),
        Variant("all warm", _bursts(optimized.WarmPool)),
    ),
    datasets={"small": lambda: 5, "medium": lambda: 40, "large": lambda: 150},
    equivalent=lambda a, b: a.answers == b.answers,
    observe=_observe,
    time_is_secondary=True,
    notes=f"simulated: bursts of {CALLERS} requests for a pool that may have {SIZE} connections",
)
