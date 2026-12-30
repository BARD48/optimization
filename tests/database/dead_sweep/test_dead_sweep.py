import asyncio

import pytest

from velopt.database import SweepingPool
from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer
from velopt.database.dead_sweep import baseline


def broken(connection):
    return connection.broken


def make(server, size=5, check=FakeConnection.execute, **options):
    return SweepingPool(
        server.connect, broken, FakeConnection.close, check=check, size=size, **options
    )


def run(work):
    async def limited():
        before = asyncio.all_tasks()
        await asyncio.wait_for(work, 5)
        assert asyncio.all_tasks() <= before | {asyncio.current_task()}

    asyncio.run(limited())


async def call(pool, value=1):
    async with pool.connection() as connection:
        return await connection.execute(value)


async def fill(pool, size):
    """Hold ``size`` connections at once, so that the pool has that many afterwards."""
    everybody = asyncio.Barrier(size)

    async def hold():
        async with pool.connection():
            await everybody.wait()

    await asyncio.gather(*(hold() for _ in range(size)))


async def failures(pool, calls):
    results = []
    for _ in range(calls):
        results += await asyncio.gather(call(pool), return_exceptions=True)
    assert all(r == 2 or isinstance(r, ConnectionLost) for r in results)
    return sum(isinstance(r, ConnectionLost) for r in results)


def test_a_restart_fails_one_caller_and_not_one_for_each_connection():
    async def work():
        server = FakeServer()
        usual = baseline.PlainPool(server.connect, broken, FakeConnection.close, size=6)
        await fill(usual, 6)
        server.restart()
        assert await failures(usual, 20) == 6
        await usual.close()

        server = FakeServer()
        pool = make(server, 6)
        await fill(pool, 6)
        server.restart()
        assert await failures(pool, 20) == 1
        assert pool.sweeps == 1
        await pool.close()
        assert not server.open

    run(work())


def test_a_healthy_pool_sends_no_statement_of_its_own():
    async def work():
        server = FakeServer()
        pool = make(server)
        await fill(pool, 5)
        assert await asyncio.gather(*(call(pool, n) for n in range(50))) == list(range(1, 51))
        assert server.statements == 50 and server.opened == 5 and pool.sweeps == 0
        await pool.close()

    run(work())


def test_live_connections_survive_a_sweep():
    async def work():
        server = FakeServer()
        pool = make(server)
        await fill(pool, 5)
        ordered = sorted(server.open, key=lambda c: c.number)
        for connection in ordered[1:]:
            connection.alive = connection.number % 2 == 1
        # Use them all at once: every dead one fails its caller, the live ones are kept.
        results = await asyncio.gather(*(call(pool) for _ in range(5)), return_exceptions=True)
        assert sum(isinstance(r, ConnectionLost) for r in results) == 2
        await fill(pool, 5)
        assert {c.number for c in server.open} == {1, 3, 5, 6, 7}
        await pool.close()

    run(work())


def test_callers_that_fail_together_share_one_sweep():
    async def work():
        server, running, most, checked = FakeServer(), 0, 0, []

        async def check(connection):
            nonlocal running, most
            running += 1
            most = max(most, running)
            checked.append(connection.number)
            await connection.execute()
            running -= 1

        pool = make(server, 8, check)
        await fill(pool, 8)
        everybody = asyncio.Barrier(3)

        async def fail():
            async with pool.connection() as connection:
                await everybody.wait()
                await connection.execute()

        server.restart()
        results = await asyncio.gather(*(fail() for _ in range(3)), return_exceptions=True)
        assert all(isinstance(r, ConnectionLost) for r in results)
        assert await call(pool) == 2
        assert pool.sweeps == 1
        assert len(checked) == len(set(checked)) == 5  # each idle one once, none twice
        assert most <= 5
        await pool.close()
        assert not server.open

    run(work())


def test_a_connection_that_was_in_use_during_a_sweep_is_checked_when_it_returns():
    async def work():
        server = FakeServer()
        pool = make(server, 3)
        await fill(pool, 3)
        async with pool.connection() as in_hand:
            server.restart()
            assert await failures(pool, 2) == 1
            assert not in_hand.broken  # nobody has tried it yet
        assert await failures(pool, 6) == 0
        assert in_hand.closed and pool.sweeps == 1
        await pool.close()

    run(work())


def test_there_are_never_more_connections_than_the_size():
    async def work():
        server = FakeServer()
        pool = make(server, 4)
        for round_ in range(5):
            work = [call(pool) for _ in range(12)]
            if round_ % 2:
                server.restart()
            await asyncio.gather(*work, return_exceptions=True)
        assert server.peak <= 4
        await pool.close()
        assert not server.open

    run(work())


def test_a_check_without_an_answer_counts_as_dead_and_holds_nobody_up():
    async def work():
        async def silent(_):
            await asyncio.Event().wait()

        server = FakeServer()
        pool = make(server, 3, silent, check_seconds=0.02)
        await fill(pool, 3)
        server.restart()
        assert await failures(pool, 4) == 1
        await pool.close()
        assert not server.open

    run(work())


@pytest.mark.parametrize("spins", range(8))
def test_a_cancelled_caller_leaks_nothing(spins):
    async def work():
        server = FakeServer()
        pool = make(server, 2)
        await fill(pool, 2)
        server.restart()
        callers = [asyncio.create_task(call(pool)) for _ in range(6)]
        for _ in range(spins):
            await asyncio.sleep(0)
        for caller in callers[1::2]:
            caller.cancel()
        await asyncio.gather(*callers, return_exceptions=True)
        await failures(pool, 2)
        await fill(pool, 2)  # both places can still be used at once
        assert len(server.open) == 2
        await pool.close()
        assert not server.open

    run(work())


def test_closing_waits_for_the_last_caller_and_refuses_new_ones():
    async def work():
        server = FakeServer()
        pool = make(server, 2)
        release = asyncio.Event()

        async def hold():
            async with pool.connection():
                await release.wait()

        holding = [asyncio.create_task(hold()) for _ in range(2)]
        await asyncio.sleep(0)
        queued = asyncio.create_task(call(pool))
        await asyncio.sleep(0)
        closing = asyncio.create_task(pool.close())
        await asyncio.sleep(0)
        with pytest.raises(RuntimeError, match="closed"):
            await call(pool)
        assert not closing.done()
        release.set()
        await closing
        await asyncio.gather(*holding)
        with pytest.raises(RuntimeError, match="closed"):
            await queued
        assert not server.open
        await pool.close()  # twice is fine

    run(work())


def test_a_server_that_refuses_connections_is_the_callers_error():
    async def work():
        server = FakeServer()
        pool = make(server, 1)
        server.up = False
        for _ in range(3):
            with pytest.raises(ConnectionLost, match="refuses"):
                await call(pool)
        server.up = True
        assert await call(pool) == 2
        await pool.close()

    run(work())


@pytest.mark.parametrize("options", [{"size": 0}, {"check_seconds": 0}])
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError, match="at least 1"):
        make(FakeServer(), **options)
