"""Busy times, a long pause in which every idle connection dies, and busy times again."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.checkout_check import baseline, optimized


@dataclass(frozen=True)
class Load:
    size: int
    calls: int


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    failed_calls: int
    extra_statements: int


async def _run(load: Load, trust_seconds: float | None) -> Outcome:
    server, now, failed = FakeServer(), 0.0, 0

    def broken(connection: FakeConnection) -> bool:
        return connection.broken

    pool: Any
    if trust_seconds is None:
        pool = baseline.TrustingPool(server.connect, broken, FakeConnection.close, size=load.size)
    else:
        pool = optimized.CheckedPool(
            server.connect,
            broken,
            FakeConnection.close,
            check=FakeConnection.execute,
            size=load.size,
            trust_seconds=trust_seconds,
            clock=lambda: now,
        )

    async def call(number: int) -> int:
        nonlocal failed
        while True:
            try:
                async with pool.connection() as connection:
                    return int(await connection.execute(number))
            except ConnectionLost:
                failed += 1

    answers: list[int] = []
    for _ in range(2):
        answers += await asyncio.gather(*(call(number) for number in range(load.size)))
        for number in range(load.calls):
            now += 1.0
            answers.append(await call(number))
        now += 3600.0
        server.restart()
    await pool.close()
    return Outcome(answers, failed, server.statements - len(answers) - failed)


def _variant(trust_seconds: float | None) -> Callable[[Any], Outcome]:
    return lambda load: asyncio.run(_run(load, trust_seconds))


SUITE = Suite(
    technique="database.checkout_check",
    variants=(
        Variant("no check", _variant(None)),
        Variant("check every time", _variant(0.0)),
        Variant("check after 30 s idle", _variant(30.0)),
    ),
    datasets={
        "small": lambda: Load(size=8, calls=40),
        "medium": lambda: Load(size=30, calls=400),
        "large": lambda: Load(size=100, calls=2000),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda outcome: {
        "failed_calls": outcome.failed_calls,
        "extra_statements": outcome.extra_statements,
    },
    time_is_secondary=True,
    notes="simulated server and clock; a caller retries a failed call",
)
