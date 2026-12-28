import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.overflow_route import OverflowRoute, RouteCounts, baseline


def run(main):
    return run_virtual(main, strict=True)


class Paths:
    """Two paths that say which one answered. ``down`` makes the preferred one fail."""

    def __init__(self, seconds=1.0):
        self.seconds, self.down = seconds, False
        self.running = self.peak = self.asked = 0

    async def preferred(self, number):
        self.asked += 1
        self.running += 1
        self.peak = max(self.peak, self.running)
        down = self.down
        try:
            await asyncio.sleep(self.seconds)
            if down:
                raise ConnectionError(number)
            return "preferred", number
        finally:
            self.running -= 1

    async def alternative(self, number):
        await asyncio.sleep(0.1)
        return "alternative", number

    def route(self, **options):
        clock = asyncio.get_running_loop().time
        return OverflowRoute(self.preferred, self.alternative, clock=clock, **options)


def test_only_so_many_wait_and_the_others_do_not():
    async def main():
        paths = Paths()
        route, now = paths.route(running=2, waiting=3), asyncio.get_running_loop().time
        started, ends = now(), []

        async def one(number):
            way, same = await route(number)
            assert same == number
            ends.append((round(now() - started, 1), way, number))

        await asyncio.gather(*(one(number) for number in range(9)))
        assert sorted(ends) == [
            (0.1, "alternative", 5),
            (0.1, "alternative", 6),
            (0.1, "alternative", 7),
            (0.1, "alternative", 8),
            (1.0, "preferred", 0),
            (1.0, "preferred", 1),
            (2.0, "preferred", 2),
            (2.0, "preferred", 3),
            (3.0, "preferred", 4),
        ]
        assert route.counts == RouteCounts(preferred=5, overflowed=4) and paths.peak == 2

    run(main())


def test_a_failure_goes_on_with_the_alternative_and_several_start_a_rest():
    async def main():
        paths = Paths()
        paths.down = True
        route = paths.route(running=1, failures=2, rest=10)
        assert (await route(1))[0] == "alternative" and not route.resting
        paths.down = False
        assert (await route(2))[0] == "preferred"  # a success starts the count again
        paths.down = True
        await route(3)
        assert not route.resting
        await route(4)
        assert route.resting and paths.asked == 4
        for number in range(5):
            assert await route(number) == ("alternative", number)
        assert paths.asked == 4 and route.counts.avoided == 5 and route.counts.failed == 3

    run(main())


def test_exactly_one_call_tries_the_path_after_the_rest():
    async def main():
        paths = Paths()
        paths.down = True
        route = paths.route(running=3, waiting=5, failures=1, rest=10)
        await route(0)
        await asyncio.sleep(10)
        ways = [way for way, _ in await asyncio.gather(*(route(n) for n in range(6)))]
        assert paths.asked == 2 and ways == ["alternative"] * 6 and route.resting
        await asyncio.sleep(5)
        await route(0)
        assert paths.asked == 2  # the failed trial began another whole rest
        await asyncio.sleep(5)
        paths.down = False
        ways = [way for way, _ in await asyncio.gather(*(route(n) for n in range(6)))]
        assert paths.asked == 3 and ways.count("preferred") == 1 and not route.resting
        ways = [way for way, _ in await asyncio.gather(*(route(n) for n in range(6)))]
        assert ways == ["preferred"] * 6

    run(main())


def test_the_line_is_sent_away_when_the_rest_begins():
    async def main():
        paths = Paths(seconds=5)
        paths.down = True
        route, now = paths.route(running=1, waiting=4, failures=1), asyncio.get_running_loop().time
        started = now()
        results = await asyncio.gather(*(route(number) for number in range(5)))
        assert results == [("alternative", number) for number in range(5)]
        assert paths.asked == 1 and now() - started == pytest.approx(5.1)
        assert route.counts == RouteCounts(preferred=1, avoided=4, failed=1)

    run(main())


def test_calls_from_before_the_rest_decide_nothing():
    async def main():
        ends = {}

        async def preferred(number):
            await ends.setdefault(number, asyncio.Event()).wait()
            if number % 2:
                raise ConnectionError
            return number

        async def alternative(number):
            return -number

        clock = asyncio.get_running_loop().time
        route = OverflowRoute(preferred, alternative, running=9, failures=1, rest=10, clock=clock)
        calls = [asyncio.create_task(route(number)) for number in range(4)]
        await asyncio.sleep(1)
        ends[1].set()
        await calls[1]
        assert route.resting
        await asyncio.sleep(5)
        ends[2].set()  # an old success does not end the rest
        assert await calls[2] == 2 and route.resting
        ends[3].set()  # an old failure does not make it longer
        await calls[3]
        await asyncio.sleep(5)
        ends[4] = asyncio.Event()
        trial = asyncio.create_task(route(4))
        await asyncio.sleep(0)
        ends[0].set()
        assert await calls[0] == 0 and route.resting
        ends[4].set()
        assert await trial == 4 and not route.resting

    run(main())


def test_a_cancelled_trial_leaves_it_to_the_next_call():
    async def main():
        paths = Paths()
        paths.down = True
        route = paths.route(running=1, failures=1, rest=1)
        await route(0)
        await asyncio.sleep(1)
        paths.down = False
        trial = asyncio.create_task(route(1))
        await asyncio.sleep(0.5)
        trial.cancel()
        await asyncio.wait({trial})
        assert trial.cancelled() and route.resting and paths.running == 0
        assert (await route(2))[0] == "preferred" and not route.resting

    run(main())


@pytest.mark.parametrize("seed", range(4))
def test_random_cancellations_lose_no_place(seed):
    async def main():
        pick, paths = random.Random(seed), Paths()
        route = paths.route(running=2, waiting=4, failures=3, rest=2)

        async def one(number):
            await asyncio.sleep(pick.random() * 40)
            paths.down = pick.random() < 0.3
            return await route(number)

        tasks = [asyncio.create_task(one(number)) for number in range(200)]
        for task in pick.sample(tasks, 80):
            await asyncio.sleep(pick.random())
            task.cancel()
        for number, task in enumerate(tasks):
            await asyncio.wait({task})
            assert task.cancelled() or task.result()[1] == number
        assert paths.peak <= 3 and paths.running == 0
        paths.down = False
        await asyncio.sleep(2)
        await route(0)
        ways = [way for way, _ in await asyncio.gather(*(route(n) for n in range(7)))]
        assert ways == ["preferred"] * 6 + ["alternative"]

    run(main())


def test_errors_that_are_not_the_fault_of_the_path():
    async def main():
        async def picky(_):
            raise ValueError("bad input")

        async def never(_):
            raise AssertionError("must not be asked")

        route = OverflowRoute(picky, never, running=1, failures=1, errors=(OSError,))
        for _ in range(3):
            with pytest.raises(ValueError, match="bad input"):
                await route(1)
        assert not route.resting and route.counts == RouteCounts(preferred=3)

        async def broken(_):
            raise OSError("both are down")

        route = OverflowRoute(broken, broken, running=1)
        with pytest.raises(OSError, match="both"):
            await route(1)

    run(main())


def test_the_answers_are_those_of_the_usual_way():
    async def main():
        async def triple(number):
            await asyncio.sleep(number % 3)
            if number % 5 == 4:
                raise TimeoutError
            return number * 3

        async def also_triple(number):
            return number * 3

        usual = baseline.QueueForPreferred(triple, also_triple, running=2)
        route = OverflowRoute(triple, also_triple, running=2, waiting=2)
        expected = await asyncio.gather(*(usual(n) for n in range(50)))
        assert await asyncio.gather(*(route(n) for n in range(50))) == expected

    run(main())


def test_wrong_arguments():
    for wrong in (
        {"running": 0},
        {"running": 1, "waiting": -1},
        {"running": 1, "failures": 0},
        {"running": 1, "rest": -1},
    ):
        with pytest.raises(ValueError, match="must hold"):
            OverflowRoute(len, len, **wrong)
