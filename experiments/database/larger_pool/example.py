"""A burst of queries for a server with four processors, with 4, 8 and 16 connections."""

from __future__ import annotations

import asyncio

from experiments.database.larger_pool import OverflowPool
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakeServer, SharedServer


async def burst(overflow: int) -> None:  # one simulated second stands for a millisecond
    work = SharedServer(processors=4, slice_seconds=5, switch_seconds=0.2)
    connections = FakeServer(connect_seconds=20)
    clock = asyncio.get_running_loop().time
    pool: OverflowPool[FakeConnection] = OverflowPool(
        connections.connect, FakeConnection.close, 4, overflow=overflow, clock=clock
    )

    async def query() -> None:
        async with pool.lease():
            await work.run(20)

    started = clock()
    await asyncio.gather(*(query() for _ in range(200)))
    print(
        f"{pool.peak:3} connections: all done after {clock() - started:.0f} ms, "
        f"server work {work.worked:.0f} ms, {work.peak} statements at a time"
    )


def main() -> None:
    for overflow in (0, 4, 12):
        run_virtual(burst(overflow))


if __name__ == "__main__":
    main()
