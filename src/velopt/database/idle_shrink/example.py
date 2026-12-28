"""A burst of twelve, then a poll that uses one connection at a time."""

from __future__ import annotations

import asyncio

from velopt.database._fakes import FakeConnection, FakeServer
from velopt.database.idle_shrink import ShrinkingPool, baseline


def broken(connection: FakeConnection) -> bool:
    return connection.broken


async def show() -> None:
    kept, shrunk = FakeServer(), FakeServer()
    usual = baseline.KeepingPool(kept.connect, broken, FakeConnection.close, maximum=20)
    pool = ShrinkingPool(
        shrunk.connect, broken, FakeConnection.close, minimum=2, maximum=20, period=0.05
    )

    async def use(which: baseline.KeepingPool | ShrinkingPool, at_once: int) -> None:
        async def call() -> None:
            async with which.connection() as connection:
                await connection.execute()

        await asyncio.gather(*(call() for _ in range(at_once)))

    for title, at_once, polls in (("burst of 12", 12, 1), ("polls, one by one", 1, 15)):
        for _ in range(polls):
            await use(usual, at_once)
            await use(pool, at_once)
            await asyncio.sleep(0.01)
        print(f"after {title:<18} keep all: {len(kept.open):>2} open   shrink: {pool.size:>2} open")
    print(f"most in use at once: {pool.peak}, so a maximum of 20 is more than it needs")
    await usual.close()
    await pool.close()


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
