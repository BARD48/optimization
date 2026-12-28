"""Fifty tenants, three of them awake. One moves to another server while it is used."""

from __future__ import annotations

import asyncio
from collections.abc import Hashable

from velopt.database._fakes import FakePool, FakeServer
from velopt.database.lazy_pools import TenantPools, baseline

TENANTS = 50


async def show() -> None:
    server = FakeServer()

    async def open_pool(target: str) -> FakePool:
        pool = FakePool(server, 5)
        pool.idle = [await server.connect(), await server.connect()]  # its minimum
        return pool

    homes: dict[Hashable, str] = {f"tenant-{n}": "server-a" for n in range(TENANTS)}
    eager = baseline.EagerPools(open_pool, FakePool.close)
    await eager.open(homes)
    print(f"all at the start: {len(server.open)} connections for {TENANTS} tenants")
    await eager.close()

    now = 0.0
    pools = TenantPools(open_pool, FakePool.close, limit=10, idle_seconds=60, clock=lambda: now)

    async def request(tenant: str) -> None:
        async with (
            pools.use(tenant, homes[tenant]) as pool,
            pool.connection() as connection,
        ):
            await connection.execute()

    await asyncio.gather(*(request(f"tenant-{n % 3}") for n in range(30)))
    print(f"on first use:     {len(server.open)} connections after 30 requests of 3 tenants")

    async with pools.use("tenant-1", "server-a") as old:
        homes["tenant-1"] = "server-b"
        async with pools.use("tenant-1", homes["tenant-1"]) as new:
            print(f"after a move:     a new pool: {new is not old}, pools open: {pools.size}")
    now = 61.0
    closed = await pools.close_idle()
    print(f"after a minute:   {closed} idle pools closed, {len(server.open)} connections left")
    await pools.close()


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
