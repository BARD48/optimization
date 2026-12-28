"""Many jobs with a lock each: one connection per job against one session for all."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import Scratch, async_runner, scratch, unavailable


@dataclass(frozen=True)
class Outcome:
    finished: list[int]
    overlaps: int
    connections: int


@dataclass
class State:
    jobs: int
    runner: asyncio.Runner
    schema: Any
    locks: Any
    connections: Callable[[], int]
    closers: list[Callable[[], Any]] = field(default_factory=list)


def _prepare(pooled: bool) -> Callable[[int], State]:
    def setup(jobs: int) -> State:
        schema = scratch()
        db: Scratch = schema.__enter__()
        runner = async_runner()

        async def open_pool() -> State:
            from psycopg_pool import AsyncConnectionPool

            from velopt.database.lock_session import baseline

            pool = AsyncConnectionPool(
                db.dsn, min_size=jobs, max_size=jobs, kwargs={"autocommit": True}, open=False
            )
            await pool.open(wait=True)
            locks = baseline.PooledLocks(pool.connection)
            return State(jobs, runner, schema, locks, lambda: jobs, [pool.close])

        async def open_session() -> State:
            from velopt.database.lock_session import optimized

            locks = optimized.LockSession(db.connect_async)
            async with locks.hold(-1):  # opens the session
                pass
            return State(jobs, runner, schema, locks, lambda: 1, [locks.close])

        return runner.run(open_pool() if pooled else open_session())

    return setup


def _teardown(state: State) -> None:
    for close in state.closers:
        state.runner.run(close())
    state.runner.close()
    state.schema.__exit__(None, None, None)


def _run(state: State) -> Outcome:
    """Every key is wanted by two jobs, so both the locks and the queue are used."""
    inside: dict[int, int] = {}
    finished: list[int] = []
    overlaps = 0

    async def job(number: int) -> None:
        nonlocal overlaps
        key = number // 2
        async with state.locks.hold(key):
            overlaps += inside.get(key, 0)
            inside[key] = 1
            await asyncio.sleep(0)
            inside[key] = 0
            finished.append(number)

    async def all_jobs() -> None:
        await asyncio.gather(*(job(number) for number in range(state.jobs)))

    state.runner.run(all_jobs())
    return Outcome(sorted(finished), overlaps, state.connections())


SUITE = Suite(
    technique="database.lock_session",
    variants=(
        Variant("lock per connection", _run, _prepare(True), _teardown, unavailable),
        Variant("one lock session", _run, _prepare(False), _teardown, unavailable),
    ),
    datasets={"small": lambda: 6, "medium": lambda: 20, "large": lambda: 60},
    equivalent=lambda a, b: a.finished == b.finished and a.overlaps == b.overlaps == 0,
    observe=lambda outcome: {"connections": outcome.connections},
    time_is_secondary=True,
    notes="the figure that matters is how many connections the locks keep busy",
)
