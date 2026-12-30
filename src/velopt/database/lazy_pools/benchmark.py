"""Many tenants of which few are active: all pools at the start against pools on demand."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._fakes import FakePool, FakeServer
from velopt.database.lazy_pools import baseline, optimized

#: A pool keeps this many connections open from its start, as most pools do.
_MINIMUM = 2


@dataclass(frozen=True)
class Load:
    tenants: int
    calls: list[int]


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    connections_at_once: int
    pools_opened: int


def load(tenants: int, calls: int, seed: int = 1) -> Load:
    pick = random.Random(seed)
    active = pick.sample(range(tenants), max(1, tenants // 10))
    return Load(tenants, [pick.choice(active) for _ in range(calls)])


async def _run(work: Load, lazy: bool) -> Outcome:
    server, opened = FakeServer(), 0

    async def open_pool(_: str) -> FakePool:
        nonlocal opened
        opened += 1
        pool = FakePool(server, 5)
        pool.idle = list(await asyncio.gather(*(server.connect() for _ in range(_MINIMUM))))
        return pool

    targets: dict[Hashable, str] = {n: f"server-{n % 3}" for n in range(work.tenants)}
    pools: Any
    if lazy:
        pools = optimized.TenantPools(open_pool, FakePool.close, limit=max(4, work.tenants // 5))
    else:
        pools = baseline.EagerPools(open_pool, FakePool.close)
        await pools.open(targets)

    async def call(number: int, tenant: int) -> int:
        async with (
            pools.use(tenant, targets[tenant]) as pool,
            pool.connection() as connection,
        ):
            return int(await connection.execute(number))

    answers: list[int] = []
    for start in range(0, len(work.calls), 10):
        batch = work.calls[start : start + 10]
        answers += await asyncio.gather(*(call(start + n, t) for n, t in enumerate(batch)))
    await pools.close()
    return Outcome(answers, server.peak, opened)


def _variant(lazy: bool) -> Callable[[Any], Outcome]:
    return lambda work: asyncio.run(_run(work, lazy))


SUITE = Suite(
    technique="database.lazy_pools",
    variants=(
        Variant("all at the start", _variant(False)),
        Variant("on first use", _variant(True)),
    ),
    datasets={
        "small": lambda: load(40, 100),
        "medium": lambda: load(300, 1000),
        "large": lambda: load(2000, 5000),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda outcome: {
        "connections_at_once": outcome.connections_at_once,
        "pools_opened": outcome.pools_opened,
    },
    time_is_secondary=True,
    notes="simulated servers; one tenant in ten is active",
)
