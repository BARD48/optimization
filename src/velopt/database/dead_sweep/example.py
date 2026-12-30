"""Eight idle connections, one restart: how many callers get an error?"""

from __future__ import annotations

import asyncio
from typing import Any

from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.dead_sweep import SweepingPool, baseline

SIZE = 8


def broken(connection: FakeConnection) -> bool:
    return connection.broken


async def errors_after_restart(server: FakeServer, pool: Any) -> int:
    async def call() -> bool:
        try:
            async with pool.connection() as connection:
                await connection.execute()
        except ConnectionLost:
            return False
        return True

    await asyncio.gather(*(call() for _ in range(SIZE)))  # opens all of them
    server.restart()
    results = [await call() for _ in range(3 * SIZE)]
    await pool.close()
    return results.count(False)


async def show() -> None:
    server = FakeServer()
    usual = baseline.PlainPool(server.connect, broken, FakeConnection.close, size=SIZE)
    print(f"{SIZE} idle connections, then the server restarts, then {3 * SIZE} calls")
    print(f"one at a time: {await errors_after_restart(server, usual)} calls fail")

    server = FakeServer()
    pool = SweepingPool(
        server.connect, broken, FakeConnection.close, check=FakeConnection.execute, size=SIZE
    )
    failed = await errors_after_restart(server, pool)
    print(f"one sweep:     {failed} call fails, {pool.sweeps} sweep, {len(server.open)} left open")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
