import asyncio

import pytest

from velopt.caching.idle_refresh import IdleRefresher, benchmark


def run(coroutine):
    async def limited():
        before = asyncio.all_tasks()
        result = await asyncio.wait_for(coroutine, 10)
        await asyncio.sleep(0)
        assert asyncio.all_tasks() - before == set(), "a task was left behind"
        return result

    return asyncio.run(limited())


class World:
    """A clock, a source and a signal that a test controls."""

    def __init__(self, **options):
        self.now, self.idle, self.loads = 0.0, True, []
        self.fail, self.gate = set(), None
        options = {"lifetime": 100, "refresh_after": 50, **options}
        self.cache = IdleRefresher(
            self.load, is_idle=self.is_idle, clock=lambda: self.now, **options
        )

    def is_idle(self):
        return self.idle

    async def load(self, key):
        self.loads.append(key)
        made = self.now
        if self.gate is not None:
            await self.gate.wait()
        if key in self.fail:
            raise OSError(f"no {key}")
        return key, made


def test_a_used_entry_is_renewed_before_it_ends_and_nobody_waits():
    async def main():
        world = World()
        await world.cache.get("a")
        await world.cache.get("a")
        world.now = 49.0
        assert await world.cache.round() == 0  # too young
        world.now = 50.0
        assert await world.cache.round() == 1 and world.cache.refreshed == 1
        world.now = 149.0
        assert await world.cache.get("a") == ("a", 50.0)
        assert world.loads == ["a", "a"]

    run(main())


def test_an_entry_that_nobody_uses_is_not_renewed():
    async def main():
        world = World()
        await world.cache.get("once")
        await world.cache.get("used")
        await world.cache.get("used")
        for now in (60.0, 120.0, 180.0):
            world.now = now
            await world.cache.round()
        assert world.loads == ["once", "used", "used"]  # renewed once, not used since

    run(main())


def test_nothing_happens_while_there_is_work_and_a_round_stops_when_it_arrives():
    async def main():
        world = World(per_round=10)
        for key in "abcd":
            await world.cache.get(key)
            await world.cache.get(key)
        world.now, world.idle = 60.0, False
        assert await world.cache.round() == 0
        answers = iter([True, True, False])
        world.is_idle = lambda: next(answers)
        world.cache._is_idle = world.is_idle
        assert await world.cache.round() == 2
        assert len(world.loads) == 6

    run(main())


def test_a_round_is_bounded_and_takes_the_most_worthwhile_first():
    async def main():
        world = World(per_round=2)
        for uses, key in ((1, "a"), (5, "b"), (3, "c")):
            for _ in range(uses + 1):
                await world.cache.get(key)
        world.now = 20.0
        for _ in range(6):
            await world.cache.get("young")  # as many uses as b, but it is younger
        world.now = 75.0
        del world.loads[:]
        assert await world.cache.round() == 2 and world.loads == ["b", "young"]
        assert await world.cache.round() == 2 and world.loads == ["b", "young", "c", "a"]
        assert await world.cache.round() == 0

    run(main())


def test_a_failure_keeps_the_old_value_until_its_own_end():
    async def main():
        world = World()
        await world.cache.get("a")
        await world.cache.get("a")
        world.fail, world.now = {"a"}, 60.0
        assert await world.cache.round() == 0
        assert str(world.cache.last_error) == "no a"
        assert await world.cache.round() == 0 and len(world.loads) == 2  # not tried again at once
        world.now = 99.0
        assert await world.cache.get("a") == ("a", 0.0)
        assert await world.cache.round() == 0 and len(world.loads) == 3  # it was used, so again
        world.now = 100.0
        with pytest.raises(OSError, match="no a"):
            await world.cache.get("a")
        world.fail = set()
        assert await world.cache.get("a") == ("a", 100.0)

    run(main())


def test_one_load_for_a_key_whoever_wants_it():
    async def main():
        world = World()
        world.gate = asyncio.Event()
        callers = [asyncio.create_task(world.cache.get("a")) for _ in range(5)]
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert world.loads == ["a"]
        world.gate.set()
        assert await asyncio.gather(*callers) == [("a", 0.0)] * 5
        await world.cache.get("a")
        world.gate.clear()
        world.now = 60.0
        rounds = [asyncio.create_task(world.cache.round()) for _ in range(2)]
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert await world.cache.get("a") == ("a", 0.0)  # the old one, without waiting
        world.now = 100.0  # it ends while the load is running
        late = asyncio.create_task(world.cache.get("a"))
        await asyncio.sleep(0)
        world.gate.set()
        assert await late == ("a", 60.0)
        assert sum(await asyncio.gather(*rounds)) == 1
        assert world.loads == ["a", "a"]

    run(main())


def test_a_cancelled_caller_does_not_stop_the_load_for_the_others():
    async def main():
        world = World()
        world.gate = asyncio.Event()
        first, second = (asyncio.create_task(world.cache.get("a")) for _ in range(2))
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        world.gate.set()
        assert await second == ("a", 0.0) and world.loads == ["a"]

    run(main())


def test_the_rounds_run_by_themselves_and_stop_at_closing():
    async def main():
        steps = asyncio.Queue()
        slept = []

        async def sleep(seconds):
            slept.append(seconds)
            await steps.get()

        world = World(sleep=sleep, every=5)
        async with world.cache:
            await world.cache.get("a")
            await world.cache.get("a")
            world.now = 60.0
            steps.put_nowait(None)
            while world.cache.refreshed == 0:
                await asyncio.sleep(0)
            with pytest.raises(RuntimeError, match="already started"):
                world.cache.start()
        assert slept[0] == 5 and world.loads == ["a", "a"]
        await world.cache.aclose()  # a second time does no harm
        with pytest.raises(RuntimeError, match="closed"):
            await world.cache.get("a")

    run(main())


def test_closing_stops_a_load_and_tells_who_waits():
    async def main():
        world = World()
        world.gate = asyncio.Event()  # is never set
        waiting = asyncio.create_task(world.cache.get("a"))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        await world.cache.aclose()
        with pytest.raises(RuntimeError, match="closed"):
            await waiting
        assert len(world.cache) == 0

    run(main())


def test_a_broken_signal_does_not_end_the_rounds():
    async def main():
        asked = 0
        fourth = asyncio.Event()

        def is_idle():
            nonlocal asked
            asked += 1
            if asked == 4:
                fourth.set()
            raise LookupError("no such sensor")

        async def no_time(seconds):
            await asyncio.sleep(0)

        now = 0.0

        async def load(key):
            return key

        cache = IdleRefresher(load, is_idle=is_idle, lifetime=9, clock=lambda: now, sleep=no_time)
        async with cache:
            await cache.get("a")
            await cache.get("a")
            now = 5.0
            await fourth.wait()
        assert isinstance(cache.last_error, LookupError)

    run(main())


def test_the_least_recently_used_entry_makes_room():
    async def main():
        world = World(max_entries=2)
        for key in ("a", "b", "a", "c", "a", "b"):
            await world.cache.get(key)
            assert len(world.cache) <= 2
        assert world.loads == ["a", "b", "c", "b"]

    run(main())


@pytest.mark.parametrize(
    "options",
    [
        {"lifetime": 0, "refresh_after": 0},
        {"refresh_after": 100},
        {"refresh_after": -1},
        {"per_round": 0},
        {"max_entries": 0},
        {"every": 0},
    ],
)
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError, match=r"needed|must be"):
        World(**options)


def test_fewer_callers_wait_in_the_benchmark():
    trace = benchmark.make(500, 30)
    request, ahead = (variant.run(trace) for variant in benchmark.SUITE.variants)
    assert request.answers == ahead.answers and ahead.waited < request.waited
