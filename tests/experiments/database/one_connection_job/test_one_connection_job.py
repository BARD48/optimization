import asyncio
from contextlib import asynccontextmanager

import pytest

from experiments.database.one_connection_job import Step, run_held_job
from experiments.database.one_connection_job.benchmark import POOL, SUITE
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import ConnectionLost, FakePool, FakeServer


class World:
    """A pool, a lock table and a list of what happened."""

    def __init__(self, size=2):
        self.server = FakeServer(statement_seconds=1)
        self.pool = FakePool(self.server, size)
        self.locks = {}
        self.events = []

    @asynccontextmanager
    async def locked(self, connection, key):
        lock = self.locks.setdefault(key, asyncio.Lock())
        async with lock:
            self.events.append(("lock", key, connection.number))
            try:
                yield
            finally:
                self.events.append(("unlock", key, connection.number))

    def step(self, name, seconds=0):
        async def prepare():
            await asyncio.sleep(seconds)
            return len(name)

        async def write(connection, value):
            self.events.append((name, value, connection.number))
            return await connection.execute(value)

        return Step(write, prepare)

    def run(self, key, *steps):
        return run_held_job(self.pool.connection, self.locked, key, steps)

    def all_free(self):
        return self.pool.in_use == 0 and not any(lock.locked() for lock in self.locks.values())


def test_all_steps_run_in_order_on_the_connection_that_has_the_lock():
    async def main():
        world = World()
        async with world.pool.connection():  # so that the job gets the second one
            assert await world.run("k", world.step("a"), world.step("bbb")) == [2, 4]
        assert world.events == [("lock", "k", 2), ("a", 1, 2), ("bbb", 3, 2), ("unlock", "k", 2)]
        assert world.pool.checkouts == 2
        assert world.all_free()

    run_virtual(main(), strict=True)


def test_a_step_without_preparation_gets_nothing():
    async def main():
        world = World()

        async def write(_connection, value):
            return value

        assert await world.run("k", Step(write)) == [None]
        assert await world.run("k") == []

    run_virtual(main(), strict=True)


def test_jobs_with_one_key_follow_each_other_and_no_job_waits_for_ever():
    async def main():
        world = World(size=3)
        jobs = [world.run("same", world.step("x", 5), world.step("y")) for _ in range(9)]
        await asyncio.wait_for(asyncio.gather(*jobs), 1000)
        kinds = [event[0] for event in world.events]
        assert kinds == ["lock", "x", "y", "unlock"] * 9

    run_virtual(main(), strict=True)


def test_an_error_ends_the_job_and_gives_everything_back():
    async def main():
        world = World()

        async def fail():
            raise OSError("the service is down")

        async def never(_connection, _value):
            raise AssertionError("not reached")

        with pytest.raises(OSError, match="service"):
            await world.run("k", world.step("a"), Step(never, fail), world.step("b"))
        assert [event[0] for event in world.events] == ["lock", "a", "unlock"]
        assert world.all_free()

    run_virtual(main(), strict=True)


@pytest.mark.parametrize("after", [2.5, 5.5])  # in the preparation, in the statement
def test_a_cancelled_job_gives_everything_back(after):
    async def main():
        world = World()
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(world.run("k", world.step("a", 5), world.step("b")), after)
        assert world.all_free()
        assert await world.run("k", world.step("a")) == [2]

    run_virtual(main(), strict=True)


def test_after_the_connection_is_lost_nothing_more_is_written():
    async def main():
        world = World()
        job = asyncio.create_task(world.run("k", world.step("a"), world.step("b", 5)))
        await asyncio.sleep(2)
        world.server.restart()  # the lock is gone as well
        with pytest.raises(ConnectionLost):
            await job
        assert world.server.statements == 2  # the second one failed
        assert world.all_free()

    run_virtual(main(), strict=True)


def test_the_pool_is_the_limit_and_others_wait_behind_the_jobs():
    borrow, hold = (variant.run(40) for variant in SUITE.variants)
    assert hold.results == borrow.results
    assert hold.overlaps == borrow.overlaps == 0
    assert hold.at_a_time == POOL < borrow.at_a_time
    assert hold.seconds > 4 * borrow.seconds
    assert hold.query_wait > 10 * borrow.query_wait
