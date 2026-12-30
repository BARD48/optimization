import asyncio

import pytest

from experiments.database.larger_pool import OverflowPool
from experiments.database.larger_pool.baseline import FixedPool
from experiments.database.larger_pool.benchmark import SUITE
from velopt.bench.virtual_time import run_virtual
from velopt.database._fakes import FakeConnection, FakeServer


def pool_for(server, size, **options):
    clock = asyncio.get_running_loop().time
    return OverflowPool(server.connect, FakeConnection.close, size, clock=clock, **options)


async def hold(pool, seconds):
    async with pool.lease() as connection:
        await asyncio.sleep(seconds)
        return connection.number


@pytest.mark.parametrize(("overflow", "most"), [(None, 6), (0, 3), (1, 4)])
def test_it_never_has_more_than_size_and_overflow(overflow, most):
    async def main():
        server = FakeServer(connect_seconds=0.1)
        pool = pool_for(server, 3, overflow=overflow)
        await asyncio.gather(*(hold(pool, 1) for _ in range(40)))
        assert pool.peak == server.peak == most
        assert (pool.in_use, pool.idle, len(server.open)) == (0, 3, 3)
        await pool.aclose()
        assert not server.open

    run_virtual(main())


def test_no_additional_connection_while_the_size_is_enough():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 2)
        for _ in range(5):
            await asyncio.gather(hold(pool, 1), hold(pool, 1))
        assert server.opened == 2
        assert pool.waited == 0

    run_virtual(main())


def test_additional_connections_are_passed_on_while_somebody_waits():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 1, overflow=1)
        await asyncio.gather(*(hold(pool, 1) for _ in range(10)))
        assert server.opened == 2  # and not a new one for every caller
        assert pool.waited == 2 * (1 + 2 + 3 + 4)

    run_virtual(main())


def test_an_error_closes_the_connection_and_frees_the_place():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 1, overflow=0)
        with pytest.raises(KeyError):
            async with pool.lease():
                raise KeyError("x")
        assert (pool.in_use, pool.idle, len(server.open)) == (0, 0, 0)
        assert await hold(pool, 1) == 2

    run_virtual(main())


def test_a_connect_that_fails_frees_the_place():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 1, overflow=0)
        server.up = False
        for _ in range(3):
            with pytest.raises(ConnectionError):
                await hold(pool, 1)
        server.up = True
        assert await asyncio.wait_for(hold(pool, 1), 5) == 1
        assert pool.in_use == 0

    run_virtual(main())


@pytest.mark.parametrize("after", [0.5, 1.5, 2.5])  # connecting, using, waiting for a place
def test_cancellation_gives_everything_back(after):
    async def main():
        server = FakeServer(connect_seconds=1)
        pool = pool_for(server, 1, overflow=0)
        first = asyncio.create_task(hold(pool, 2))
        second = asyncio.create_task(hold(pool, 1))
        await asyncio.sleep(after)
        victim = second if after == 2.5 else first
        victim.cancel()
        done = await asyncio.gather(first, second, return_exceptions=True)
        assert [type(one) for one in done].count(asyncio.CancelledError) == 1
        assert pool.in_use == 0
        assert len(server.open) == pool.idle == 1
        assert await asyncio.wait_for(hold(pool, 1), 5)

    run_virtual(main())


def test_somebody_who_gave_up_waiting_does_not_keep_the_pool_large():
    async def main():
        server = FakeServer()
        pool = pool_for(server, 1, overflow=1)
        holders = [asyncio.create_task(hold(pool, 2)) for _ in range(2)]
        waiting = asyncio.create_task(hold(pool, 2))
        await asyncio.sleep(1)
        waiting.cancel()
        await asyncio.gather(*holders)
        assert len(server.open) == pool.idle == 1

    run_virtual(main())


def test_a_busy_server_finishes_the_same_with_twice_the_connections():
    n, two_n = (variant.run(80) for variant in SUITE.variants)
    assert two_n.answers == n.answers
    assert two_n.seconds == pytest.approx(n.seconds, rel=0.05)
    assert two_n.worked > n.worked
    assert two_n.waited < n.waited
    assert (n.at_a_time, two_n.at_a_time) == (4, 8)


@pytest.mark.parametrize("make", [FixedPool, OverflowPool])
def test_arguments(make):
    with pytest.raises(ValueError, match="size"):
        make(None, None, 0)
    with pytest.raises(ValueError, match="overflow"):
        OverflowPool(None, None, 1, overflow=-1)
