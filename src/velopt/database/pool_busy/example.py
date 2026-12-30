"""The same time limit in two situations, and what the caller learns."""

from __future__ import annotations

import asyncio

from velopt.database._fakes import FakePool, FakeServer
from velopt.database.pool_busy import Busy, Down, LastSuccess, acquire_or_busy, baseline


async def show() -> None:
    now = 0.0
    pool = FakePool(FakeServer(), 1)
    seen = LastSuccess(lambda: now)

    async def usual() -> str:
        try:
            async with baseline.acquire(pool.connection, wait=0.02):
                return "served"
        except TimeoutError:
            return "TimeoutError"

    async def told() -> str:
        try:
            async with acquire_or_busy(pool.connection, seen, wait=0.02, down_after=30):
                return "served"
        except Busy as error:
            return f"Busy: {error}"
        except Down as error:
            return f"Down: {error}"

    print(f"pool is free:           {await usual():<13} | {await told()}")
    async with pool.connection():
        print(f"pool is full:           {await usual():<13} | {await told()}")
        now = 120.0  # two minutes in which nothing came back
        print(f"nothing works any more: {await usual():<13} | {await told()}")
    print(f"it works again:         {await usual():<13} | {await told()}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
