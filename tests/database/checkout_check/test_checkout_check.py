import asyncio

import pytest

from velopt.database import CheckedPool
from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.checkout_check import baseline


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def broken(connection):
    return connection.broken


def make(server, clock, size=4, check=FakeConnection.execute, **options):
    options = {"trust_seconds": 30, **options}
    return CheckedPool(
        server.connect, broken, FakeConnection.close, check=check, size=size, clock=clock, **options
    )


def run(work):
    async def limited():
        await asyncio.wait_for(work, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(limited())


async def call(pool, value=1):
    async with pool.connection() as connection:
        return await connection.execute(value)


async def fill(pool, size):
    everybody = asyncio.Barrier(size)

    async def hold():
        async with pool.connection():
            await everybody.wait()

    await asyncio.gather(*(hold() for _ in range(size)))


def test_the_caller_never_meets_a_connection_that_died_while_idle():
    async def work():
        server, clock = FakeServer(), Clock()
        usual = baseline.TrustingPool(server.connect, broken, FakeConnection.close, size=4)
        await fill(usual, 4)
        server.restart()
        with pytest.raises(ConnectionLost):
            await call(usual)
        await usual.close()

        server = FakeServer()
        pool = make(server, clock)
        await fill(pool, 4)
        clock.now += 31
        server.restart()
        assert [await call(pool, n) for n in range(10)] == list(range(1, 11))
        await pool.close()
        assert not server.open

    run(work())


def test_a_busy_connection_is_not_checked_and_an_idle_one_once():
    async def work():
        server, clock = FakeServer(), Clock()
        pool = make(server, clock)
        await call(pool)
        for _ in range(20):
            clock.now += 30  # exactly the limit still counts as fresh
            await call(pool)
        assert server.statements == 21
        clock.now += 30.5
        await call(pool)
        await call(pool)
        assert server.statements == 24  # one check, two calls
        assert server.opened == 1
        await pool.close()

    run(work())


def test_a_checkout_makes_a_limited_number_of_attempts():
    async def work():
        server, clock = FakeServer(), Clock()
        pool = make(server, clock, 10, attempts=2)
        await fill(pool, 10)
        clock.now += 60
        server.restart()
        assert await call(pool) == 2
        assert server.statements == 3  # two dead ones, then a new one without a check
        assert server.opened == 11
        await fill(pool, 10)
        assert len(server.open) == 10 and all(c.alive for c in server.open)
        await pool.close()
        assert not server.open

    run(work())


def test_a_check_that_hangs_is_given_up():
    async def work():
        async def silent(_):
            await asyncio.Event().wait()

        server, clock = FakeServer(), Clock()
        pool = make(server, clock, 1, silent, check_seconds=0.02)
        await call(pool)
        clock.now += 60
        assert await call(pool) == 2
        assert server.opened == 2
        await pool.close()
        assert not server.open

    run(work())


def test_a_server_that_is_away_is_the_callers_error_and_not_a_loop():
    async def work():
        server, clock = FakeServer(), Clock()
        pool = make(server, clock, 3)
        await fill(pool, 3)
        clock.now += 60
        server.restart()
        server.up = False
        with pytest.raises(ConnectionLost, match="refuses"):
            await call(pool)
        server.up = True
        assert await call(pool) == 2
        await pool.close()

    run(work())


@pytest.mark.parametrize("spins", range(9))
def test_a_cancelled_caller_leaks_nothing(spins):
    async def work():
        server, clock = FakeServer(), Clock()
        pool = make(server, clock, 2)
        await fill(pool, 2)
        clock.now += 60
        callers = [asyncio.create_task(call(pool)) for _ in range(5)]
        for _ in range(spins):
            await asyncio.sleep(0)
        for caller in callers[::2]:
            caller.cancel()
            caller.cancel()
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert all(r == 2 or isinstance(r, asyncio.CancelledError) for r in results)
        await fill(pool, 2)
        await asyncio.sleep(0)
        assert len(server.open) == 2
        await pool.close()
        assert not server.open

    run(work())


def test_a_connection_whose_check_was_cut_off_is_not_used_again():
    async def work():
        checking = asyncio.Event()

        async def check(connection):
            checking.set()
            await asyncio.Event().wait()

        server, clock = FakeServer(), Clock()
        pool = make(server, clock, 1, check)
        await call(pool)
        clock.now += 60
        caller = asyncio.create_task(call(pool))
        await checking.wait()
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert await call(pool) == 2 and server.opened == 2
        await pool.close()
        assert not server.open

    run(work())


def test_closing_waits_for_callers_and_refuses_new_ones():
    async def work():
        server, clock = FakeServer(), Clock()
        pool = make(server, clock, 2)
        release = asyncio.Event()

        async def hold():
            async with pool.connection():
                await release.wait()

        holding = asyncio.create_task(hold())
        await asyncio.sleep(0)
        closing = asyncio.create_task(pool.close())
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


@pytest.mark.parametrize(
    "options", [{"size": 0}, {"attempts": 0}, {"trust_seconds": -1}, {"check_seconds": 0}]
)
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError, match="must"):
        make(FakeServer(), Clock(), **options)
