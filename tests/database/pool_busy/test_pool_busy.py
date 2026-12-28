import asyncio

import pytest

from velopt.database import Busy, Down, LastSuccess, acquire_or_busy
from velopt.database._fakes import FakePool, FakeServer

SHORT = 0.02


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def run(work):
    async def limited():
        await asyncio.wait_for(work, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(limited())


async def call(pool, seen, value=1, **options):
    async with acquire_or_busy(pool.connection, seen, **{"wait": SHORT, **options}) as connection:
        return await connection.execute(value)


def test_a_free_connection_is_simply_used():
    async def work():
        pool = FakePool(FakeServer(), 2)
        assert await call(pool, LastSuccess(), 4) == 5
        assert pool.in_use == 0

    run(work())


def test_a_full_pool_that_works_is_busy_and_says_when_to_return():
    async def work():
        clock = Clock()
        pool, seen = FakePool(FakeServer(), 1), LastSuccess(clock)
        await call(pool, seen)
        clock.now = 30  # the last success is exactly as old as allowed
        async with pool.connection():
            with pytest.raises(Busy, match="again in 7 s") as caught:
                await call(pool, seen, down_after=30, retry_after=7)
        assert caught.value.retry_after == 7
        assert await call(pool, seen) == 2

    run(work())


def test_a_pool_in_which_nothing_worked_for_long_is_down():
    async def work():
        clock = Clock()
        pool, seen = FakePool(FakeServer(), 1), LastSuccess(clock)
        async with pool.connection():
            with pytest.raises(Down):  # nothing ever worked
                await call(pool, seen)
        await call(pool, seen)
        async with pool.connection():
            clock.now = 30.5
            with pytest.raises(Down, match="lately"):
                await call(pool, seen, down_after=30)
        await call(pool, seen)
        async with pool.connection():
            with pytest.raises(Busy):  # one success is enough to be busy again
                await call(pool, seen, down_after=30)

    run(work())


def test_the_end_of_long_work_counts_as_a_success_and_a_failure_does_not():
    async def work():
        clock = Clock()
        pool, seen = FakePool(FakeServer(), 1), LastSuccess(clock)
        async with acquire_or_busy(pool.connection, seen, wait=SHORT):
            clock.now = 100
        assert seen.within(0)
        with pytest.raises(KeyError):
            async with acquire_or_busy(pool.connection, seen, wait=SHORT):
                clock.now = 200
                raise KeyError("the caller's own error")
        assert not seen.within(99) and seen.within(100)
        assert pool.in_use == 0

    run(work())


def test_callers_are_served_in_the_order_they_came():
    async def work():
        pool, seen, order = FakePool(FakeServer(), 2), LastSuccess(), []

        async def job(number):
            async with acquire_or_busy(pool.connection, seen, wait=5) as connection:
                order.append(number)
                await connection.execute()

        await asyncio.gather(*(job(number) for number in range(20)))
        assert order == list(range(20))

    run(work())


def test_a_caller_that_gave_up_does_not_keep_its_place():
    async def work():
        pool, seen = FakePool(FakeServer(), 1), LastSuccess()
        await call(pool, seen)
        async with pool.connection():
            results = await asyncio.gather(
                *(call(pool, seen) for _ in range(5)), return_exceptions=True
            )
            assert [type(result) for result in results] == [Busy] * 5
            patient = asyncio.create_task(call(pool, seen, 8, wait=5))
            await asyncio.sleep(0)
        assert await patient == 9
        assert pool.in_use == 0

    run(work())


@pytest.mark.parametrize("spins", range(6))
def test_a_cancelled_caller_leaks_nothing(spins):
    async def work():
        pool, seen = FakePool(FakeServer(), 1), LastSuccess()
        callers = [asyncio.create_task(call(pool, seen, wait=5)) for _ in range(5)]
        for _ in range(spins):
            await asyncio.sleep(0)
        for caller in callers[::2]:
            caller.cancel()
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert all(r == 2 or isinstance(r, asyncio.CancelledError) for r in results)
        assert results[1] == results[3] == 2
        assert pool.in_use == 0 and await call(pool, seen) == 2

    run(work())


def test_the_pools_own_errors_are_not_renamed():
    async def work():
        server = FakeServer()
        pool, seen = FakePool(server, 1), LastSuccess()
        server.up = False
        with pytest.raises(ConnectionError, match="refuses"):
            await call(pool, seen)

        class Impatient:
            async def __aenter__(self):
                raise TimeoutError("the pool's own limit")

            async def __aexit__(self, *_):
                pytest.fail("it was never entered")

        with pytest.raises(TimeoutError, match="own limit"):
            async with acquire_or_busy(Impatient, seen, wait=5):
                pytest.fail("there is no connection")

    run(work())


def test_a_time_limit_of_the_caller_is_not_taken_for_ours():
    async def work():
        pool, seen = FakePool(FakeServer(), 1), LastSuccess()
        async with pool.connection():
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(SHORT):
                    await call(pool, seen, wait=5)

    run(work())


@pytest.mark.parametrize("options", [{"wait": 0}, {"down_after": 0}, {"retry_after": -1}])
def test_wrong_settings_are_refused(options):
    async def work():
        with pytest.raises(ValueError, match="must be positive"):
            await call(FakePool(FakeServer(), 1), LastSuccess(), **options)

    run(work())
