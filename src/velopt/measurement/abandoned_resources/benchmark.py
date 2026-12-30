"""A limit on the holding time against the watch, on a pool with two leaking paths and one job
that rightly holds its connection for a long time."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.measurement.abandoned_resources import baseline, optimized


class Connection:
    def __init__(self, number: int) -> None:
        self.number = number


class Pool:
    """Makes a new connection for every acquire, so that leaks never block the run."""

    def __init__(self) -> None:
        self.busy: set[Connection] = set()
        self.made = 0

    async def acquire(self) -> Connection:
        await asyncio.sleep(0)
        self.made += 1
        connection = Connection(self.made)
        self.busy.add(connection)
        return connection

    async def release(self, connection: Connection) -> None:
        await asyncio.sleep(0.01)  # reset the session
        self.busy.discard(connection)


async def forgets_after_error(pool: Pool) -> None:
    connection = await pool.acquire()
    try:
        raise OSError("bad answer")
    except OSError:
        return
    await pool.release(connection)


async def cancelled_in_release(pool: Pool) -> None:
    connection = await pool.acquire()
    await pool.release(connection)


async def tidy(pool: Pool) -> None:
    connection = await pool.acquire()
    await asyncio.sleep(0.02)
    await pool.release(connection)


async def long_job(pool: Pool) -> None:
    connection = await pool.acquire()
    await asyncio.sleep(1000)
    await pool.release(connection)


async def traffic(pool: Pool, requests: int, look: Callable[[], object]) -> tuple[int, int]:
    """Run the requests, look once, and say how many connections are lost and how many of the
    busy ones belong to a job that is still at work."""
    draw = random.Random(requests)
    jobs = [asyncio.create_task(long_job(pool)) for _ in range(3)]
    for _ in range(requests):
        kind = draw.choices((tidy, forgets_after_error, cancelled_in_release), (90, 6, 4))[0]
        task = asyncio.create_task(kind(pool))
        if kind is cancelled_in_release:
            await asyncio.sleep(0.005)  # now it is inside the release
            task.cancel()
        await asyncio.wait({task})
    await asyncio.sleep(100)
    look()
    lost, working = len(pool.busy) - len(jobs), len(jobs)
    for job in jobs:
        job.cancel()
    await asyncio.wait(jobs)
    return lost, working


@dataclass(frozen=True)
class Found:
    lost: int
    reported: int
    false_alarms: int
    lines: int


def _by_age(requests: int) -> Found:
    async def run() -> Found:
        pool, age = Pool(), baseline.HeldTooLong(60, asyncio.get_running_loop().time)
        acquire, release = pool.acquire, pool.release

        async def acquire_noted() -> Connection:
            connection = await acquire()
            age.taken(connection)
            return connection

        async def release_noted(connection: Connection) -> None:
            await release(connection)
            age.released(connection)

        pool.acquire, pool.release = acquire_noted, release_noted  # type: ignore[method-assign]
        overdue: list[int] = []
        lost, _ = await traffic(pool, requests, lambda: overdue.append(len(age.overdue())))
        return Found(lost, overdue[0], overdue[0] - lost, overdue[0])

    return run_virtual(run())


def _watched(requests: int) -> Found:
    async def run() -> Found:
        pool = Pool()
        watch = optimized.LeaseWatch(grace=0, clock=asyncio.get_running_loop().time)
        with watch:
            watch.instrument(pool)
            watch.note_cancels()
            found: list[int] = []
            lost, _ = await traffic(pool, requests, lambda: found.append(watch.check()))
            return Found(lost, found[0], found[0] - lost, len(watch.causes()))

    return run_virtual(run())


def _facts(found: Found) -> Mapping[str, float]:
    return {"lost": found.lost, "false_alarms": found.false_alarms, "lines_to_read": found.lines}


SUITE = Suite(
    technique="measurement.abandoned_resources",
    variants=(Variant("held too long", _by_age), Variant("lease watch", _watched)),
    datasets={"small": lambda: 100, "medium": lambda: 1000, "large": lambda: 5000},
    equivalent=lambda a, b: a.lost == b.lost,
    observe=_facts,
    time_is_secondary=True,
    notes="false_alarms: connections reported although their user is still at work; "
    "lines_to_read: entries of the report",
)
