"""A pool that is full, a pool that works, and a server that is gone, with callers for each."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._fakes import FakeConnection, FakePool, FakeServer
from velopt.database.pool_busy import baseline, optimized

SIZE, WAIT = 4, 0.005


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    refused: int
    kinds: dict[str, int]


async def _run(callers: int, tell_apart: bool) -> Outcome:
    server, now = FakeServer(), 0.0
    pool = FakePool(server, SIZE)
    seen = optimized.LastSuccess(lambda: now)
    kinds: Counter[str] = Counter()

    def borrow() -> AbstractAsyncContextManager[FakeConnection]:
        if tell_apart:
            return optimized.acquire_or_busy(pool.connection, seen, wait=WAIT, down_after=30)
        return baseline.acquire(pool.connection, wait=WAIT)

    async def call(number: int) -> int | None:
        try:
            async with borrow() as connection:
                return await connection.execute(number)
        except (TimeoutError, optimized.Busy, optimized.Down) as error:
            kinds[type(error).__name__] += 1
            return None

    answers = [await call(number) for number in range(callers)]  # it works
    holders = [pool.connection() for _ in range(SIZE)]
    for holder in holders:
        await holder.__aenter__()
    full = await asyncio.gather(*(call(number) for number in range(callers)))
    now = 100.0  # nothing has worked for a long time: the connections hang
    gone = await asyncio.gather(*(call(number) for number in range(callers)))
    for holder in holders:
        await holder.__aexit__(None, None, None)
    answers += [await call(number) for number in range(callers)]
    await pool.close()
    return Outcome([a for a in answers if a is not None], [*full, *gone].count(None), dict(kinds))


def _variant(tell_apart: bool) -> Callable[[Any], Outcome]:
    return lambda callers: asyncio.run(_run(callers, tell_apart))


SUITE = Suite(
    technique="database.pool_busy",
    variants=(
        Variant("one error for all", _variant(False)),
        Variant("busy or down", _variant(True)),
    ),
    datasets={"small": lambda: 20, "medium": lambda: 500, "large": lambda: 1500},
    equivalent=lambda a, b: a.answers == b.answers and a.refused == b.refused,
    observe=lambda outcome: {
        "refused": outcome.refused,
        "said_busy": outcome.kinds.get("Busy", 0),
        "said_down": outcome.kinds.get("Down", 0),
    },
    time_is_secondary=True,
    notes="simulated; the same callers are served and refused, the question is what they are told",
)
