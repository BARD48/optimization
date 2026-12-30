import asyncio
import random

import pytest

from velopt.database import TenantPools, TooManyPools


class Pool:
    def __init__(self, target):
        self.target = target
        self.users = 0
        self.closed = False


class Factory:
    """Opens pools, can be told to wait or to fail, and knows how many are open."""

    def __init__(self):
        self.opened = []
        self.open_now = 0
        self.most = 0
        self.failures = 0
        self.gate = asyncio.Event()
        self.gate.set()

    async def open(self, target):
        self.open_now += 1
        self.most = max(self.most, self.open_now)
        try:
            await self.gate.wait()
            await asyncio.sleep(0)
            if self.failures:
                self.failures -= 1
                raise ConnectionError(f"{target} refuses")
        except BaseException:
            self.open_now -= 1
            raise
        self.opened.append(Pool(target))
        return self.opened[-1]

    async def close(self, pool):
        assert not pool.closed, "closed twice"
        assert pool.users == 0, "closed while somebody used it"
        pool.closed = True
        await asyncio.sleep(0)
        self.open_now -= 1


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def run(work):
    async def limited():
        factory, clock = Factory(), Clock()
        await asyncio.wait_for(work(factory, clock), 5)
        assert factory.open_now == 0
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(limited())


def make(factory, clock, limit=5, idle_seconds=60):
    return TenantPools(
        factory.open, factory.close, limit=limit, idle_seconds=idle_seconds, clock=clock
    )


async def visit(pools, tenant, target="a", spins=1):
    async with pools.use(tenant, target) as pool:
        assert not pool.closed and pool.target == target
        pool.users += 1
        try:
            for _ in range(spins):
                await asyncio.sleep(0)
            assert not pool.closed
        finally:
            pool.users -= 1
        return pool


def test_a_pool_is_opened_once_by_the_first_users_together():
    async def work(factory, clock):
        pools = make(factory, clock)
        assert pools.size == 0
        got = await asyncio.gather(*(visit(pools, "one") for _ in range(20)))
        assert len(set(map(id, got))) == 1 and len(factory.opened) == 1
        await visit(pools, "two")
        assert pools.size == len(factory.opened) == 2
        await pools.close()

    run(work)


def test_the_first_user_may_leave_while_the_pool_opens():
    async def work(factory, clock):
        pools = make(factory, clock)
        factory.gate.clear()
        users = [asyncio.create_task(visit(pools, "one")) for _ in range(3)]
        await asyncio.sleep(0)
        users[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await users[0]
        factory.gate.set()
        assert await users[1] is await users[2]
        assert len(factory.opened) == 1
        await pools.close()

    run(work)


def test_a_pool_whose_users_all_left_while_it_opened_is_still_closed():
    async def work(factory, clock):
        pools = make(factory, clock)
        factory.gate.clear()
        user = asyncio.create_task(visit(pools, "one"))
        await asyncio.sleep(0)
        user.cancel()
        await asyncio.gather(user, return_exceptions=True)
        assert await pools.close_idle() == 0  # not open yet, so not idle either
        factory.gate.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        clock.now = 60
        assert await pools.close_idle() == 1
        await pools.close()

    run(work)


def test_a_failed_open_reaches_all_who_waited_and_the_next_one_tries_again():
    async def work(factory, clock):
        pools = make(factory, clock, limit=1)
        factory.failures = 1
        results = await asyncio.gather(
            *(visit(pools, "one") for _ in range(4)), return_exceptions=True
        )
        assert [str(error) for error in results] == ["a refuses"] * 4
        assert pools.size == 0
        assert (await visit(pools, "one")).target == "a"
        await pools.close()

    run(work)


def test_a_changed_target_gives_a_new_pool_and_the_old_one_is_closed_by_its_last_user():
    async def work(factory, clock):
        pools = make(factory, clock)
        async with pools.use("one", "a") as old:
            async with pools.use("one", "b") as new:
                assert (old.target, new.target) == ("a", "b")
                assert not old.closed and pools.size == 2
            await asyncio.sleep(0)
            assert not old.closed
        await asyncio.sleep(0)
        assert old.closed and not new.closed
        assert await visit(pools, "one", "b") is new
        await pools.close()
        assert new.closed

    run(work)


def test_only_pools_that_were_idle_long_enough_are_closed():
    async def work(factory, clock):
        pools = make(factory, clock)
        await visit(pools, "old")
        async with pools.use("busy", "a") as busy:
            clock.now = 59
            await visit(pools, "young")
            assert await pools.close_idle() == 0
            clock.now = 60
            assert await pools.close_idle() == 1
            assert [pool.closed for pool in factory.opened] == [True, False, False]
            clock.now = 1000
            assert await pools.close_idle() == 1
            assert not busy.closed
        assert await pools.close_idle() == 0  # its idle time begins when the last user leaves
        clock.now = 1060
        assert await pools.close_idle() == 1
        assert pools.size == 0
        await pools.close()

    run(work)


def test_at_the_limit_the_pool_idle_for_longest_makes_room():
    async def work(factory, clock):
        pools = make(factory, clock, limit=2)
        for clock.now, tenant in enumerate(["one", "two", "one", "three"]):
            await visit(pools, tenant)
        assert [pool.closed for pool in factory.opened] == [False, True, False]
        assert factory.most == 2  # the old one is gone before the new one is opened
        async with pools.use("one", "a"), pools.use("three", "a"):
            with pytest.raises(TooManyPools, match="all 2"):
                await visit(pools, "four")
        await visit(pools, "four")
        await pools.close()

    run(work)


@pytest.mark.parametrize("seed", range(6))
def test_no_order_of_events_closes_a_pool_in_use_or_breaks_the_limit(seed):
    async def work(factory, clock):
        pick = random.Random(seed)
        pools = make(factory, clock, limit=3, idle_seconds=2)
        refused = served = 0

        async def user():
            nonlocal refused, served
            for _ in range(15):
                try:
                    await visit(pools, pick.randrange(5), pick.choice("aab"), pick.randrange(4))
                    served += 1
                except TooManyPools:
                    refused += 1
                    await asyncio.sleep(0)
                except ConnectionError:
                    pass

        async def trouble():
            for _ in range(60):
                clock.now += 1
                if pick.random() < 0.2:
                    factory.failures += 1
                await pools.close_idle()
                await asyncio.sleep(0)

        async def impatient():
            for _ in range(30):
                task = asyncio.create_task(visit(pools, pick.randrange(5)))
                for _ in range(pick.randrange(4)):
                    await asyncio.sleep(0)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        await asyncio.gather(*(user() for _ in range(4)), trouble(), impatient())
        assert served > 0 and factory.most <= 3
        await pools.close()

    run(work)


def test_closing_waits_for_users_and_refuses_new_ones():
    async def work(factory, clock):
        pools = make(factory, clock)
        release = asyncio.Event()

        async def hold(tenant, target):
            async with pools.use(tenant, target):
                await release.wait()

        users = [asyncio.create_task(hold("one", target)) for target in "ab"]
        await visit(pools, "two")
        closing = asyncio.create_task(pools.close())
        for _ in range(5):
            await asyncio.sleep(0)
        assert not closing.done()
        with pytest.raises(RuntimeError, match="closed"):
            await visit(pools, "one")
        release.set()
        await closing
        await asyncio.gather(*users)
        await pools.close()

    run(work)


@pytest.mark.parametrize("options", [{"limit": 0}, {"idle_seconds": -1}])
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError, match="must"):
        make(Factory(), Clock(), **options)
