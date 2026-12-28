"""One burst, then a long quiet time in which one connection is used now and then."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._fakes import FakeConnection, FakeServer
from velopt.database.idle_shrink import baseline, optimized


@dataclass(frozen=True)
class Load:
    burst: int
    quiet_periods: int
    calls_each: int = 5


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    connection_periods: int
    opened: int


async def _run(load: Load, shrink: bool) -> Outcome:
    server = FakeServer()
    period_over = asyncio.Event()

    async def sleep(_: float) -> None:
        await period_over.wait()

    def broken(connection: FakeConnection) -> bool:
        return connection.broken

    pool: Any
    if shrink:
        pool = optimized.ShrinkingPool(
            server.connect,
            broken,
            FakeConnection.close,
            minimum=1,
            maximum=load.burst,
            sleep=sleep,
        )
    else:
        pool = baseline.KeepingPool(
            server.connect, broken, FakeConnection.close, maximum=load.burst
        )

    async def call(number: int) -> int:
        async with pool.connection() as connection:
            return int(await connection.execute(number))

    answers = list(await asyncio.gather(*(call(number) for number in range(load.burst * 2))))
    held = 0
    for _ in range(load.quiet_periods):
        answers += [await call(number) for number in range(load.calls_each)]
        period_over.set()
        await asyncio.sleep(0)
        period_over.clear()
        await asyncio.sleep(0)
        held += len(server.open)
    answers += await asyncio.gather(*(call(number) for number in range(load.burst)))
    await pool.close()
    return Outcome(answers, held, server.opened)


def _variant(shrink: bool) -> Callable[[Any], Outcome]:
    return lambda load: asyncio.run(_run(load, shrink))


SUITE = Suite(
    technique="database.idle_shrink",
    variants=(
        Variant("keep all", _variant(False)),
        Variant("close the unneeded", _variant(True)),
    ),
    datasets={
        "small": lambda: Load(burst=10, quiet_periods=20),
        "medium": lambda: Load(burst=40, quiet_periods=200),
        "large": lambda: Load(burst=200, quiet_periods=1000),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda outcome: {
        "connection_periods": outcome.connection_periods,
        "opened": outcome.opened,
    },
    time_is_secondary=True,
    notes="simulated; connection_periods adds up the connections open at the end of each period",
)
