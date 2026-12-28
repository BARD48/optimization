import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.hot_swap_limit import SwappableLimit


def run(main):
    return run_virtual(main, strict=True)


async def hold(limit, seconds, log=None, name=None):
    async with limit:
        if log is not None:
            log.append(name)
        await asyncio.sleep(seconds)


class Watched(SwappableLimit):
    """Checks the limit at every single moment at which one more is let in."""

    @property
    def _running(self):
        return self.__dict__.get("number", 0)

    @_running.setter
    def _running(self, number):
        assert number <= self._running or number <= self.limit
        self.__dict__["number"] = number


@pytest.mark.parametrize("seed", range(6))
def test_nobody_ever_enters_above_the_limit(seed):
    async def main():
        pick, limit, log = random.Random(seed), Watched(3), []
        tasks = [
            asyncio.create_task(hold(limit, pick.random() * 3, log, number))
            for number in range(200)
        ]
        while not all(task.done() for task in tasks):
            await asyncio.sleep(pick.random())
            limit.resize(pick.choice((1, 2, 5, 9, 30)))
            if pick.random() < 0.5:
                pick.choice(tasks).cancel()
        assert log == sorted(log)  # in order of arrival
        assert len(log) >= sum(not task.cancelled() for task in tasks)
        assert (limit.running, limit.waiting) == (0, 0)

    run(main())


def test_an_increase_wakes_waiting_tasks_at_once():
    async def main():
        limit = SwappableLimit(1)
        tasks = [asyncio.create_task(hold(limit, 100)) for _ in range(6)]
        await asyncio.sleep(1)
        assert (limit.running, limit.waiting) == (1, 5)
        limit.resize(4)
        assert (limit.running, limit.waiting) == (4, 2)
        await asyncio.gather(*tasks)

    run(main())


def test_a_decrease_stops_nobody_and_counts_as_blocks_end():
    async def main():
        limit, log = SwappableLimit(4), []
        now = asyncio.get_running_loop().time
        started = now()
        running = [asyncio.create_task(hold(limit, seconds)) for seconds in (1, 2, 3, 4)]
        await asyncio.sleep(0)
        limit.resize(2)
        late = [asyncio.create_task(hold(limit, 10, log, number)) for number in range(2)]
        await asyncio.sleep(2.5)
        assert limit.running == 2 and log == []  # two have ended, and nobody took their places
        await asyncio.sleep(1)
        assert limit.running == 2 and log == [0]
        await asyncio.gather(*running, *late)
        assert now() - started == pytest.approx(14)

    run(main())


def test_a_place_that_comes_together_with_a_cancellation_is_passed_on():
    async def main():
        limit = SwappableLimit(1)
        await limit.acquire()
        first, second = (asyncio.create_task(hold(limit, 0)) for _ in range(2))
        await asyncio.sleep(1)
        limit.release()  # the first one has the place, but has not run yet
        first.cancel()
        await asyncio.wait_for(second, 1)
        assert first.cancelled() and limit.running == 0

    run(main())


def test_errors_free_the_place():
    async def main():
        limit = SwappableLimit(1)
        for _ in range(3):
            with pytest.raises(LookupError):
                async with limit:
                    raise LookupError
        assert limit.running == 0

    run(main())


def test_wrong_use():
    with pytest.raises(ValueError, match="at least 1"):
        SwappableLimit(0)

    async def main():
        limit = SwappableLimit(5)
        with pytest.raises(ValueError, match="at least 1"):
            limit.resize(0)
        assert limit.limit == 5
        with pytest.raises(RuntimeError, match="more often"):
            limit.release()

    run(main())
