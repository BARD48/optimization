"""The night is over, a firewall has cut the idle connections, and the first users arrive."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.checkout_check import CheckedPool, baseline

SIZE, CALLS = 5, 20


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def broken(connection: FakeConnection) -> bool:
    return connection.broken


async def two_days(server: FakeServer, make: Callable[[Clock], Any]) -> str:
    clock = Clock()
    pool = make(clock)

    async def call() -> bool:
        try:
            async with pool.connection() as connection:
                await connection.execute()
        except ConnectionLost:
            return False
        return True

    await asyncio.gather(*(call() for _ in range(SIZE)))
    clock.now += 8 * 3600.0
    server.restart()  # what the firewall did, seen from here
    before = server.statements
    results = [await call() for _ in range(CALLS)]
    extra = server.statements - before - CALLS
    await pool.close()
    return f"{results.count(False)} of {CALLS} calls fail, {extra} statements for checks"


async def show() -> None:
    server = FakeServer()
    usual = await two_days(
        server,
        lambda clock: baseline.TrustingPool(
            server.connect, broken, FakeConnection.close, size=SIZE
        ),
    )
    print(f"no check:         {usual}")
    server = FakeServer()
    checked = await two_days(
        server,
        lambda clock: CheckedPool(
            server.connect,
            broken,
            FakeConnection.close,
            check=FakeConnection.execute,
            size=SIZE,
            trust_seconds=30,
            clock=clock,
        ),
    )
    print(f"check after idle: {checked}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
