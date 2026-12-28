"""Five callers come at the same moment, right after the start and once more later."""

from __future__ import annotations

import asyncio
from itertools import pairwise
from typing import Any

from experiments.database.warm_minimum import WarmPool
from experiments.database.warm_minimum.baseline import OnDemandPool
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakeServer


async def day(name: str, make: Any) -> None:
    server = FakeServer(connect_seconds=0.05, statement_seconds=0.02)
    clock = asyncio.get_running_loop().time
    pool = make(server.connect, FakeConnection.close, 40)

    async def request() -> None:
        async with pool.lease() as connection:
            for _ in range(10):
                await connection.execute()

    times = [clock()]
    await pool.start()
    times.append(clock())
    for _ in range(2):
        await asyncio.gather(*(request() for _ in range(5)))
        times.append(clock())
    start, first, second = (f"{b - a:.2f} s" for a, b in pairwise(times))
    print(f"{name:10} start {start}, first burst {first}, second {second}, ", end="")
    print(f"open connections {len(server.open)}")
    await pool.aclose()


def main() -> None:
    run_virtual(day("on demand", OnDemandPool))
    run_virtual(day("warm", WarmPool))


if __name__ == "__main__":
    main()
