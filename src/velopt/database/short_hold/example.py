"""Two connections and four jobs that need a second one: one way stops, the other finishes."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Sequence

from velopt.database._fakes import FakeConnection, FakePool, FakeServer
from velopt.database.short_hold import HoldError, StepPool, baseline, read_wait_write

JOBS, SIZE, LIMIT = 4, 2, 0.3


def read(connection: FakeConnection) -> Awaitable[int]:
    return connection.execute(1)


def write(connection: FakeConnection, value: int) -> Awaitable[int]:
    return connection.execute(value)


async def outcome(jobs: Sequence[Awaitable[int]]) -> str:
    """What the jobs answered, or that they stood still until the time was up."""
    try:
        return f"finished: {await asyncio.wait_for(asyncio.gather(*jobs), LIMIT)}"
    except TimeoutError:
        return f"stalled: no job finished within {LIMIT} s"


async def show() -> None:
    pool = FakePool(FakeServer(), SIZE)

    async def second_connection(value: int) -> int:
        await asyncio.sleep(0)  # by now every connection is taken
        async with pool.connection() as connection:
            return await connection.execute(value)

    held = [
        baseline.read_wait_write(pool.connection, read, second_connection, write)
        for _ in range(JOBS)
    ]
    print(f"{JOBS} jobs, {SIZE} connections, each job needs a second one for a moment")
    print(f"held for the job: {await outcome(held)}")

    steps = StepPool(pool.connection)
    short = [read_wait_write(steps, read, second_connection, write) for _ in range(JOBS)]
    print(f"held per step:    {await outcome(short)}")

    try:
        async with steps.step(), steps.step():
            print("never reached")
    except HoldError as error:
        print(f"nested checkout:  HoldError: {error}")
    print(f"connections still out: {pool.in_use}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
