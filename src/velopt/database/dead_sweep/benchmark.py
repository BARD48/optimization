"""A full pool, a restart of the server, and callers that try again when a statement fails."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.dead_sweep import baseline, optimized


@dataclass(frozen=True)
class Load:
    size: int
    calls: int


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    failed_calls: int
    statements_before: int
    statements_after: int


def _pool(server: FakeServer, size: int, sweep: bool) -> Any:
    def broken(connection: FakeConnection) -> bool:
        return connection.broken

    if sweep:
        return optimized.SweepingPool(
            server.connect, broken, FakeConnection.close, check=FakeConnection.execute, size=size
        )
    return baseline.PlainPool(server.connect, broken, FakeConnection.close, size=size)


async def _run(load: Load, sweep: bool) -> Outcome:
    server = FakeServer()
    pool = _pool(server, load.size, sweep)
    failed = 0

    async def call(number: int) -> int:
        nonlocal failed
        while True:
            try:
                async with pool.connection() as connection:
                    return int(await connection.execute(number))
            except ConnectionLost:
                failed += 1

    fill = await asyncio.gather(*(call(number) for number in range(load.size)))
    before = server.statements
    server.restart()
    answers = [await call(number) for number in range(load.calls)]
    after = server.statements - before
    await pool.close()
    return Outcome([*fill, *answers], failed, before, after)


def _variant(sweep: bool) -> Callable[[Any], Outcome]:
    return lambda load: asyncio.run(_run(load, sweep))


SUITE = Suite(
    technique="database.dead_sweep",
    variants=(
        Variant("one at a time", _variant(False)),
        Variant("one sweep", _variant(True)),
    ),
    datasets={
        "small": lambda: Load(size=10, calls=40),
        "medium": lambda: Load(size=50, calls=400),
        "large": lambda: Load(size=200, calls=2000),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda outcome: {
        "failed_calls": outcome.failed_calls,
        "statements_before": outcome.statements_before,
        "statements_after": outcome.statements_after,
    },
    time_is_secondary=True,
    notes="simulated server; a caller retries a failed call, so all answers are equal in the end",
)
