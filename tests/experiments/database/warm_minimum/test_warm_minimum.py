import asyncio

import pytest

from experiments.database.warm_minimum import WarmPool
from experiments.database.warm_minimum.baseline import OnDemandPool
from experiments.database.warm_minimum.benchmark import SUITE
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import ConnectionLost, FakeConnection, FakeServer


def pool_for(server, size, **options):
    return WarmPool(server.connect, FakeConnection.close, size, **options)


async def use(pool, statements=1):
    async with pool.lease() as connection:
        for _ in range(statements):
            await connection.execute()
        return connection.number


def test_the_minimum_is_there_before_the_first_lease():
    async def main():
        server = FakeServer(connect_seconds=5)
        pool = pool_for(server, 8, minimum=6)
        clock = asyncio.get_running_loop().time
        started = clock()
        await pool.start()
        assert clock() - started == 5  # all at the same time
        assert (pool.idle, server.opened) == (6, 6)
        await asyncio.gather(*(use(pool) for _ in range(6)))
        assert clock() - started == 5
        await pool.aclose()
        assert not server.open

    run_virtual(main(), strict=True)


def test_it_grows_from_the_minimum_to_the_size_and_not_further():
    async def main():
        server = FakeServer(connect_seconds=1, statement_seconds=1)
        pool = pool_for(server, 5, minimum=2)
        await pool.start()
        await asyncio.gather(*(use(pool) for _ in range(30)))
        assert server.peak == server.opened == pool.idle == 5

    run_virtual(main(), strict=True)


def test_without_a_minimum_all_are_opened():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 4)
        await pool.start()
        assert server.opened == 4

    run_virtual(main(), strict=True)


def test_a_start_that_fails_in_the_middle_leaves_nothing_open():
    async def main():
        server = FakeServer()
        calls = 0

        async def connect():
            nonlocal calls
            calls += 1
            number = calls
            await asyncio.sleep(number)
            if number == 3:
                raise ConnectionLost("too many connections")
            return await server.connect()

        pool = WarmPool(connect, FakeConnection.close, 5)
        with pytest.raises(ConnectionLost, match="too many"):
            await pool.start()
        assert (server.opened, len(server.open), pool.idle) == (2, 0, 0)

    run_virtual(main(), strict=True)


def test_a_cancelled_start_leaves_nothing_open():
    async def main():
        server = FakeServer(connect_seconds=1)

        delays = iter([1, 2, 3, 4])

        async def connect():
            await asyncio.sleep(next(delays))
            return await server.connect()

        pool = WarmPool(connect, FakeConnection.close, 4)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(pool.start(), 3.5)
        assert (server.opened, len(server.open), pool.idle) == (2, 0, 0)

    run_virtual(main(), strict=True)


def test_a_lost_connection_is_replaced():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 3, minimum=2)
        await pool.start()
        server.restart()
        with pytest.raises(ConnectionLost):
            await use(pool)
        assert (pool.idle, pool.in_use, server.opened) == (2, 0, 3)
        assert await use(pool) == 3

    run_virtual(main(), strict=True)


def test_a_replacement_that_fails_does_not_hide_the_first_error():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 2, minimum=1)
        await pool.start()
        server.up = False
        with pytest.raises(KeyError):
            async with pool.lease():
                raise KeyError("x")
        assert (pool.idle, len(server.open)) == (0, 0)
        with pytest.raises(ConnectionLost, match="refuses"):
            await use(pool)
        server.up = True
        assert await use(pool) == 2

    run_virtual(main(), strict=True)


def test_only_the_first_burst_is_earlier_and_many_connections_do_nothing():
    on_demand, warm = (variant.run(3) for variant in SUITE.variants)
    assert warm.answers == on_demand.answers
    assert on_demand.first_burst - warm.first_burst == pytest.approx(0.03)  # one login
    assert warm.later_bursts == on_demand.later_bursts
    assert warm.idle_connection_seconds > 5 * on_demand.idle_connection_seconds
    assert (on_demand.opened, warm.opened) == (6, 40)


@pytest.mark.parametrize("minimum", [-1, 4])
def test_arguments(minimum):
    for make in (WarmPool, OnDemandPool):
        with pytest.raises(ValueError, match="size"):
            make(None, None, 0)
    with pytest.raises(ValueError, match="minimum"):
        WarmPool(None, None, 3, minimum=minimum)
