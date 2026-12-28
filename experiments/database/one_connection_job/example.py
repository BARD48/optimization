"""Twelve jobs that mostly wait for something else, with a pool of three connections."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Hashable
from contextlib import asynccontextmanager
from typing import Any

from experiments.database.one_connection_job import Step, run_held_job
from experiments.database.one_connection_job.baseline import run_job
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakePool, FakeServer


async def jobs(held: bool) -> None:
    pool = FakePool(FakeServer(statement_seconds=0.02), size=3)
    clock = asyncio.get_running_loop().time
    running = most = 0

    @asynccontextmanager
    async def locked(*_: Hashable) -> AsyncIterator[None]:  # every job has a key of its own
        nonlocal running, most
        running += 1
        most = max(most, running)
        yield
        running -= 1

    async def call_a_service() -> int:
        await asyncio.sleep(0.5)
        return 1

    async def write(connection: FakeConnection, value: Any) -> int:
        return await connection.execute(value)

    steps = [Step(write, call_a_service)] * 3
    started = clock()
    run: Any = run_held_job if held else run_job
    await asyncio.gather(*(run(pool.connection, locked, key, steps) for key in range(12)))
    name = "one held for the job" if held else "borrowed per step"
    print(f"{name:21} {clock() - started:5.2f} s, {most:2} jobs at a time")


def main() -> None:
    run_virtual(jobs(held=False))
    run_virtual(jobs(held=True))


if __name__ == "__main__":
    main()
