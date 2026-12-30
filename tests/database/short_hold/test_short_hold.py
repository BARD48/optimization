import asyncio

import pytest

from velopt.database import HoldError, StepPool, read_wait_write
from velopt.database._fakes import FakePool, FakeServer
from velopt.database.short_hold import baseline

HANG = 5


def run(work):
    async def limited():
        return await asyncio.wait_for(work, HANG)

    return asyncio.run(limited())


def read(connection):
    return connection.execute(1)


def write(connection, value):
    return connection.execute(value)


async def finishes(jobs, spins=500):
    """Whether the jobs end within many turns of the loop; nothing here waits for a clock."""
    tasks = [asyncio.ensure_future(job) for job in jobs]
    for _ in range(spins):
        await asyncio.sleep(0)
    done = all(task.done() for task in tasks)
    for task in tasks:
        task.cancel()
    return done, await asyncio.gather(*tasks, return_exceptions=True)


def test_the_answers_are_those_of_the_usual_way():
    async def work():
        pool = FakePool(FakeServer(), 3)
        steps = StepPool(pool.connection)

        async def service(value):
            await asyncio.sleep(0)
            return value * 10

        usual = await asyncio.gather(
            *(baseline.read_wait_write(pool.connection, read, service, write) for _ in range(9))
        )
        short = await asyncio.gather(
            *(read_wait_write(steps, read, service, write) for _ in range(9))
        )
        assert usual == short == [21] * 9

    run(work())


@pytest.mark.parametrize("size", [1, 2, 8])
def test_a_job_that_needs_a_second_connection_stops_one_way_and_not_the_other(size):
    async def work():
        def second(pool):
            async def ask(value):
                await asyncio.sleep(0)
                async with pool.connection() as connection:
                    return await connection.execute(value)

            return ask

        # A larger pool is no cure: as many jobs as connections are enough at any size.
        stuck = FakePool(FakeServer(), size)
        done, _ = await finishes(
            [
                baseline.read_wait_write(stuck.connection, read, second(stuck), write)
                for _ in range(size)
            ]
        )
        assert not done

        pool = FakePool(FakeServer(), size)
        steps = StepPool(pool.connection)
        done, answers = await finishes(
            [read_wait_write(steps, read, second(pool), write) for _ in range(size * 4)]
        )
        assert done and answers == [4] * size * 4
        assert pool.in_use == 0 and pool.peak <= size

    run(work())


def test_nothing_is_held_while_a_job_waits():
    async def work():
        pool = FakePool(FakeServer(), 2)
        seen = []

        async def service(value):
            seen.append(pool.in_use)
            return value

        await read_wait_write(StepPool(pool.connection), read, service, write)
        assert seen == [0]

    run(work())


def test_a_second_checkout_in_the_same_task_is_refused_even_when_one_is_free():
    async def work():
        pool = FakePool(FakeServer(), 5)
        steps = StepPool(pool.connection)
        async with steps.step() as connection:
            with pytest.raises(HoldError, match="second"):
                async with steps.step():
                    pytest.fail("the nested step must not begin")
            assert await connection.execute(1) == 2  # the first one is not disturbed
            assert pool.in_use == 1
        async with steps.step():  # and afterwards the task may borrow again
            pass
        assert pool.in_use == 0

    run(work())


def test_an_external_wait_is_refused_while_a_connection_is_held():
    async def work():
        steps = StepPool(FakePool(FakeServer(), 1).connection)
        called = []

        async def service():
            called.append(1)
            return 7

        async with steps.step():
            with pytest.raises(HoldError, match="wait"):
                await steps.outside(service)
        assert called == []
        assert await steps.outside(service) == 7

    run(work())


def test_other_tasks_may_borrow_meanwhile():
    async def work():
        pool = FakePool(FakeServer(), 2)
        steps = StepPool(pool.connection)

        async def other():
            async with steps.step() as connection:
                return await connection.execute(5)

        async with steps.step():
            assert await asyncio.create_task(other()) == 6

    run(work())


def test_an_error_in_a_step_gives_the_connection_back():
    async def work():
        pool = FakePool(FakeServer(), 1)
        steps = StepPool(pool.connection)

        async def fail(*_):
            raise KeyError("no such row")

        for stage in ("read", "wait", "write"):
            parts = {"read": read, "wait": fail, "write": write} | {stage: fail}
            with pytest.raises(KeyError):
                await read_wait_write(steps, parts["read"], parts["wait"], parts["write"])
            assert pool.in_use == 0

    run(work())


def test_a_cancelled_job_leaves_nothing_behind_wherever_it_was():
    async def work():
        pool = FakePool(FakeServer(), 1)
        steps = StepPool(pool.connection)

        async def service(value):
            await asyncio.sleep(0)
            return value

        cancelled = 0
        for spins in range(40):
            blocker = asyncio.create_task(read_wait_write(steps, read, service, write))
            job = asyncio.create_task(read_wait_write(steps, read, service, write))
            for _ in range(spins):
                await asyncio.sleep(0)
            job.cancel()
            result = (await asyncio.gather(job, return_exceptions=True))[0]
            cancelled += isinstance(result, asyncio.CancelledError)
            assert await blocker == 3
            assert pool.in_use == 0
            assert await read_wait_write(steps, read, service, write) == 3
        assert 5 < cancelled < 40  # both sides of the end were tried

    run(work())
