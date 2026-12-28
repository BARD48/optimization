import asyncio

import pytest

from velopt.reliability.readiness_evidence import Readiness, Saturated
from velopt.reliability.readiness_evidence.benchmark import SUITE


class Dependency:
    """A check with a counter, a switchable error and a door that can be held shut."""

    def __init__(self):
        self.checks = 0
        self.error = None
        self.door = asyncio.Event()
        self.door.set()

    async def __call__(self):
        self.checks += 1
        await self.door.wait()
        if self.error:
            raise self.error


class World:
    def __init__(self, *names, **options):
        self.now = 1000.0
        self.dependencies = {name: Dependency() for name in names}
        self.readiness = Readiness(self.dependencies, clock=lambda: self.now, **options)

    async def state(self, name="db"):
        report = await self.readiness.report()
        return report.ready, report.dependencies[name]


def run(main):
    async def checked():
        await main()
        await asyncio.sleep(0)
        assert asyncio.all_tasks() - {asyncio.current_task(), outer} == set()

    async def outermost():
        nonlocal outer
        outer = asyncio.current_task()
        await asyncio.wait_for(checked(), 5)

    outer = None
    asyncio.run(outermost())


def test_recent_use_answers_without_a_check():
    async def main():
        world = World("db", max_age=10)
        world.readiness.saw("db")
        for age in (0, 5, 10):
            world.now = 1000 + age
            ready, state = await world.state()
            assert ready and (state.state, state.age, state.stale) == ("up", age, False)
        assert world.dependencies["db"].checks == 0
        world.now += 0.1
        ready, state = await world.state()
        assert ready and state.age == 0 and world.dependencies["db"].checks == 1
        await world.state()  # a successful check is evidence as well
        assert world.dependencies["db"].checks == 1

    run(main)


def test_many_probes_share_one_check():
    async def main():
        world = World("db", "cache")
        for dependency in world.dependencies.values():
            dependency.door.clear()
        probes = [asyncio.create_task(world.state()) for _ in range(20)]
        for _ in range(3):
            await asyncio.sleep(0)
        assert not any(probe.done() for probe in probes)
        for dependency in world.dependencies.values():
            dependency.door.set()
        assert all(ready for ready, _ in await asyncio.gather(*probes))
        assert [one.checks for one in world.dependencies.values()] == [1, 1]

    run(main)


@pytest.mark.parametrize(
    ("error", "state", "ready", "detail"),
    [
        (ConnectionRefusedError("nobody"), "unreachable", False, "nobody"),
        (RuntimeError("odd"), "unreachable", False, "RuntimeError"),
        (Saturated("pool is full"), "busy", True, "pool is full"),
        (TimeoutError(), "slow", False, "no answer"),
    ],
)
def test_what_a_failed_check_means(error, state, ready, detail):
    async def main():
        world = World("db", "cache")
        world.dependencies["db"].error = error
        got_ready, got = await world.state()
        assert (got_ready, got.state, got.age, got.stale) == (ready, state, None, True)
        assert detail in got.detail
        assert (await world.state("cache"))[1].state == "up"

    run(main)


def test_a_slow_dependency_is_tolerated_for_a_while_and_a_dead_one_is_not():
    async def main():
        world = World("db", max_age=10, grace=60)
        world.readiness.saw("db")
        world.dependencies["db"].error = TimeoutError()
        world.now += 60
        ready, state = await world.state()
        assert ready and (state.state, state.age, state.stale) == ("slow", 60, True)
        world.now += 1
        assert not (await world.state())[0]
        world.readiness.saw("db")
        world.now += 11
        world.dependencies["db"].error = ConnectionError()
        assert not (await world.state())[0]

    run(main)


def test_a_failed_check_is_not_repeated_during_the_pause_but_real_use_wins():
    async def main():
        world = World("db", pause=2)
        world.dependencies["db"].error = ConnectionError()
        for _ in range(5):
            assert not (await world.state())[0]
        assert world.dependencies["db"].checks == 1
        world.readiness.saw("db")
        assert (await world.state())[1].state == "up"
        world.now += 100
        world.dependencies["db"].error = None
        assert (await world.state())[0] and world.dependencies["db"].checks == 2

    run(main)


def test_a_check_that_hangs_is_slow_and_ended():
    async def main():
        world = World("db", timeout=0.01)
        world.dependencies["db"].door.clear()
        ready, state = await world.state()
        assert not ready and state.state == "slow"
        while world.readiness._dependencies["db"].running:
            await asyncio.sleep(0)

    run(main)


def test_a_check_that_ignores_its_limit_does_not_hold_up_the_probe():
    async def main():
        ended = asyncio.Event()

        async def stubborn():
            while not ended.is_set():
                try:
                    await ended.wait()
                except asyncio.CancelledError:
                    continue

        readiness = Readiness({"db": stubborn}, timeout=0.01)
        report = await readiness.report()
        assert not report.ready and report.dependencies["db"].state == "slow"
        ended.set()
        while readiness._dependencies["db"].running:
            await asyncio.sleep(0)

    run(main)


def test_a_cancelled_probe_does_not_disturb_the_others():
    async def main():
        world = World("db")
        world.dependencies["db"].door.clear()
        first, second = (asyncio.create_task(world.state()) for _ in range(2))
        for _ in range(3):
            await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        world.dependencies["db"].door.set()
        assert (await second)[0] and world.dependencies["db"].checks == 1

    run(main)


def test_real_use_during_a_check_counts_at_once():
    async def main():
        world = World("db", timeout=0.01)
        world.dependencies["db"].door.clear()
        probe = asyncio.create_task(world.state())
        await asyncio.sleep(0)
        world.readiness.saw("db")
        ready, state = await probe
        assert ready and state.state == "up" and not state.stale
        while world.readiness._dependencies["db"].running:
            await asyncio.sleep(0)

    run(main)


@pytest.mark.skipif(not hasattr(asyncio, "eager_task_factory"), reason="new in Python 3.12")
def test_tasks_that_start_eagerly():
    async def main():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        world = World("db", max_age=1, pause=0)
        world.dependencies["db"].error = ConnectionError()
        assert (await world.state())[1].state == "unreachable"
        world.dependencies["db"].error = None
        assert (await world.state())[1].state == "up"

    run(main)


def test_no_dependencies_and_wrong_arguments():
    async def main():
        report = await Readiness({}).report()
        assert report.ready and report.dependencies == {}
        with pytest.raises(KeyError):
            Readiness({}).saw("unknown")

    run(main)
    for wrong in ({"max_age": -1}, {"timeout": 0}, {"pause": -1}, {"grace": -1}):
        with pytest.raises(ValueError):
            Readiness({}, **wrong)


def test_the_benchmark_gives_the_same_answers_with_fewer_checks():
    everything, evidence = (variant.run(30) for variant in SUITE.variants)
    assert everything.answers == evidence.answers and False in evidence.answers
    assert evidence.checks == 30 and everything.checks > 200
