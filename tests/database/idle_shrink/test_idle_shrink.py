import asyncio

import pytest

from velopt.database import ShrinkingPool
from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.idle_shrink import baseline


class Periods:
    """A ``sleep`` that ends when the test says that a period is over."""

    def __init__(self):
        self.sleeping = []

    async def __call__(self, seconds):
        self.seconds = seconds
        waiter = asyncio.get_running_loop().create_future()
        self.sleeping.append(waiter)
        await waiter

    async def end_one(self):
        for waiter in self.sleeping:
            if not waiter.done():
                waiter.set_result(None)
        self.sleeping.clear()
        for _ in range(5):
            await asyncio.sleep(0)


def broken(connection):
    return connection.broken


def make(server, periods, minimum=1, maximum=10):
    return ShrinkingPool(
        server.connect,
        broken,
        FakeConnection.close,
        minimum=minimum,
        maximum=maximum,
        period=30,
        sleep=periods,
    )


def run(work):
    async def limited():
        await asyncio.wait_for(work, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(limited())


async def call(pool, value=1):
    async with pool.connection() as connection:
        return await connection.execute(value)


async def burst(pool, size):
    everybody = asyncio.Barrier(size)

    async def hold():
        async with pool.connection():
            await everybody.wait()

    await asyncio.gather(*(hold() for _ in range(size)))
    await asyncio.sleep(0)


def test_what_a_burst_opened_is_closed_after_a_quiet_period():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods, minimum=2)
        await burst(pool, 8)
        assert pool.size == len(server.open) == 8 and pool.peak == 8
        await periods.end_one()
        assert pool.size == len(server.open) == 2
        assert periods.sleeping == []  # at the minimum there is no timer left
        assert await call(pool) == 2
        await pool.close()
        assert not server.open

    run(work())


def test_polls_do_not_keep_the_pool_large():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods)
        usual = baseline.KeepingPool(server.connect, broken, FakeConnection.close, maximum=10)
        await burst(pool, 10)
        await burst(usual, 10)
        for _ in range(40):  # often enough to touch each connection, if they took turns
            await call(pool)
            await call(usual)
        await periods.end_one()
        assert pool.size == 1
        assert len(server.open) == 11  # the usual pool still has its ten
        await pool.close()
        await usual.close()

    run(work())


def test_only_what_was_idle_all_the_time_is_closed():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods)
        await burst(pool, 8)
        await call(pool)
        await burst(pool, 5)  # five were needed for a moment in this period
        await call(pool)
        await periods.end_one()
        assert pool.size == 5
        await periods.end_one()
        assert pool.size == 1
        await pool.close()

    run(work())


def test_a_connection_in_use_is_never_closed():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods, minimum=0)
        await burst(pool, 4)
        async with pool.connection() as one, pool.connection() as two:
            for _ in range(3):
                await periods.end_one()
            assert pool.size == 2 and not one.closed and not two.closed
            assert await one.execute(1) == await two.execute(1) == 2
        for _ in range(2):
            await periods.end_one()
        assert pool.size == 0 and not server.open
        assert await call(pool) == 2  # from nothing it grows again
        await pool.close()

    run(work())


def test_it_grows_again_and_shrinks_again():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods)
        for _ in range(3):
            await burst(pool, 6)
            assert pool.size == 6
            await periods.end_one()
            await periods.end_one()
            assert pool.size == 1
        assert server.opened == 1 + 3 * 5
        await pool.close()

    run(work())


def test_the_maximum_holds_and_callers_wait_in_order():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods, maximum=3)
        order = []

        async def job(number):
            async with pool.connection() as connection:
                order.append(number)
                await connection.execute()

        await asyncio.gather(*(job(number) for number in range(20)))
        assert order == list(range(20)) and server.peak == 3 and pool.peak == 3
        await pool.close()

    run(work())


def test_a_broken_connection_is_not_kept():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods, maximum=1)
        await call(pool)
        server.restart()
        with pytest.raises(ConnectionLost):
            await call(pool)
        assert await call(pool) == 2 and server.opened == 2
        server.restart()
        with pytest.raises(ConnectionLost):
            await call(pool)
        server.up = False
        with pytest.raises(ConnectionLost, match="refuses"):
            await call(pool)
        assert pool.size == 0
        await pool.close()
        assert not server.open

    run(work())


@pytest.mark.parametrize("spins", range(7))
def test_a_cancelled_caller_leaks_nothing(spins):
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods, maximum=2)
        callers = [asyncio.create_task(call(pool)) for _ in range(6)]
        for _ in range(spins):
            await asyncio.sleep(0)
        for caller in callers[::2]:
            caller.cancel()
        await asyncio.gather(*callers, return_exceptions=True)
        await burst(pool, 2)
        assert pool.size == len(server.open) == 2
        await pool.close()
        assert not server.open

    run(work())


def test_closing_waits_for_callers_refuses_new_ones_and_stops_the_timer():
    async def work():
        server, periods = FakeServer(), Periods()
        pool = make(server, periods)
        await burst(pool, 5)
        release = asyncio.Event()

        async def hold():
            async with pool.connection():
                await release.wait()

        holding = asyncio.create_task(hold())
        await asyncio.sleep(0)
        closing = asyncio.create_task(pool.close())
        for _ in range(5):
            await asyncio.sleep(0)
        assert not closing.done()
        release.set()
        await closing
        await holding
        assert not server.open
        with pytest.raises(RuntimeError, match="closed"):
            await call(pool)
        await pool.close()

    run(work())


@pytest.mark.parametrize(("minimum", "maximum"), [(-1, 3), (4, 3), (0, 0)])
def test_wrong_limits_are_refused(minimum, maximum):
    with pytest.raises(ValueError, match="must hold"):
        make(FakeServer(), Periods(), minimum, maximum)


def test_a_period_must_be_positive():
    with pytest.raises(ValueError, match="period"):
        ShrinkingPool(None, None, None, minimum=0, maximum=1, period=0)
