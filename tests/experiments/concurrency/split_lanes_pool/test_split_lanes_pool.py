import asyncio
import random

import pytest

from experiments.concurrency.split_lanes_pool import SplitLanes, baseline
from velopt.bench.virtual_time import run_virtual


def run(main):
    return run_virtual(main, strict=True)


@pytest.mark.parametrize("seed", range(4))
def test_each_lane_keeps_its_limit_and_its_order(seed):
    async def main():
        pick, places = random.Random(seed), {"a": 1, "b": 3, "c": 5}
        lanes = SplitLanes(places)
        running, peak = dict.fromkeys(places, 0), dict.fromkeys(places, 0)
        order = {lane: [] for lane in places}

        async def job(number, lane, seconds):
            async with lanes.place(lane):
                order[lane].append(number)
                running[lane] += 1
                peak[lane] = max(peak[lane], running[lane])
                await asyncio.sleep(seconds)
                running[lane] -= 1

        await asyncio.gather(*(job(n, pick.choice("abc"), pick.random()) for n in range(150)))
        assert peak == places
        assert all(numbers == sorted(numbers) for numbers in order.values())

    run(main())


def test_a_flood_in_one_lane_neither_disturbs_nor_uses_the_other():
    async def main():
        now, ends = asyncio.get_running_loop().time, {}

        async def job(pool, name, lane, seconds):
            async with pool.place(lane):
                await asyncio.sleep(seconds)
            ends[name] = now() - started

        split = SplitLanes({"short": 2, "long": 2})
        for pool, short, last in ((baseline.SharedPool(4), 21, 20), (split, 1, 40)):
            started = now()
            jobs = [job(pool, number, "long", 10) for number in range(8)]
            await asyncio.gather(*jobs, job(pool, "short", "short", 1))
            assert max(ends[number] for number in range(8)) == pytest.approx(last)
            assert ends["short"] == pytest.approx(short)

    run(main())


def test_errors_and_cancellations_free_the_place():
    async def main():
        lanes = SplitLanes({"a": 1})

        async def hold():
            async with lanes.place("a"):
                await asyncio.sleep(10)

        with pytest.raises(LookupError):
            async with lanes.place("a"):
                raise LookupError
        holding, waiting = asyncio.create_task(hold()), asyncio.create_task(hold())
        await asyncio.sleep(1)
        waiting.cancel()
        holding.cancel()
        await asyncio.wait({holding, waiting})
        async with asyncio.timeout(1), lanes.place("a"):
            await asyncio.sleep(0)

    run(main())


def test_wrong_lanes():
    for wrong in ({}, {"a": 1, "b": 0}):
        with pytest.raises(ValueError, match="at least one place"):
            SplitLanes(wrong)

    async def main():
        with pytest.raises(ValueError, match="no lane 'x'; there are a, b"):
            async with SplitLanes({"a": 1, "b": 1}).place("x"):
                raise AssertionError("must not run")

    run(main())
