"""Jobs that ask a slow service between two statements, on a small pool."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._fakes import FakeConnection, FakePool, FakeServer
from velopt.database.short_hold import baseline, optimized


@dataclass(frozen=True)
class Load:
    jobs: int
    pool: int
    service_seconds: float = 0.002


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    idle_but_held: int
    checkouts: int


async def _run(load: Load, by_step: bool) -> Outcome:
    pool = FakePool(FakeServer(), load.pool)
    steps = optimized.StepPool(pool.connection)
    held = 0

    async def service(value: int) -> int:
        nonlocal held
        held = max(held, pool.in_use - pool.server.busy)
        await asyncio.sleep(load.service_seconds)
        return value * 3

    def job(number: int) -> Awaitable[int]:
        def read(connection: FakeConnection) -> Awaitable[int]:
            return connection.execute(number)

        def write(connection: FakeConnection, value: int) -> Awaitable[int]:
            return connection.execute(value)

        if by_step:
            return optimized.read_wait_write(steps, read, service, write)
        return baseline.read_wait_write(pool.connection, read, service, write)

    answers = await asyncio.gather(*(job(number) for number in range(load.jobs)))
    await pool.close()
    return Outcome(list(answers), held, pool.checkouts)


def _variant(by_step: bool) -> Callable[[Any], Outcome]:
    return lambda load: asyncio.run(_run(load, by_step))


SUITE = Suite(
    technique="database.short_hold",
    variants=(
        Variant("held for the job", _variant(False)),
        Variant("held per step", _variant(True)),
    ),
    datasets={
        "small": lambda: Load(jobs=6, pool=2),
        "medium": lambda: Load(jobs=40, pool=4),
        "large": lambda: Load(jobs=160, pool=8),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda outcome: {
        "idle_but_held": outcome.idle_but_held,
        "checkouts": outcome.checkouts,
    },
    notes="same pool, same service time; the service and the database are simulated",
)
