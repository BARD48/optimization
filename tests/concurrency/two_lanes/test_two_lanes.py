import asyncio
import random

import pytest

from velopt.concurrency.two_lanes import TooHeavy, TwoLanes
from velopt.concurrency.two_lanes.baseline import OneLane


def run(main):
    async def guarded():
        await asyncio.wait_for(main, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(guarded())


async def turns(count=5):
    for _ in range(count):
        await asyncio.sleep(0)


def test_each_lane_keeps_its_own_limit_and_all_results_arrive():
    async def main():
        lanes, pick = TwoLanes(light=3, heavy=2), random.Random(1)
        now, most = {"light": 0, "heavy": 0}, {"light": 0, "heavy": 0}

        async def job(number):
            async def work(lane):
                now[lane] += 1
                most[lane] = max(most[lane], now[lane])
                try:
                    await turns(pick.randrange(6))
                    if lane == "light" and number % 10 == 0:
                        raise TooHeavy
                    return number * 2
                finally:
                    now[lane] -= 1

            return await lanes.run(work, heavy=number % 7 == 0)

        async def in_one_lane(number):
            return await OneLane(5).run(lambda lane: asyncio.sleep(0, number * 2))

        results = await asyncio.gather(*(job(number) for number in range(300)))
        assert results == await asyncio.gather(*(in_one_lane(number) for number in range(300)))
        assert most == {"light": 3, "heavy": 2}
        heavy = sum(number % 7 == 0 for number in range(300))
        moved = sum(number % 10 == 0 and number % 7 != 0 for number in range(300))
        assert (lanes.ran_light, lanes.ran_heavy) == (300 - heavy, heavy + moved)
        assert lanes.escalated == moved

    run(main())


@pytest.mark.parametrize("blocked", ["light", "heavy"])
def test_a_full_lane_does_not_hold_up_the_other(blocked):
    async def main():
        lanes, release = TwoLanes(1, 1), asyncio.Event()

        async def endless(lane):
            await release.wait()

        async def quick(lane):
            return lane

        full = [asyncio.create_task(lanes.run(endless, heavy=blocked == "heavy")) for _ in range(5)]
        await turns()
        other = "heavy" if blocked == "light" else "light"
        for _ in range(10):
            assert await lanes.run(quick, heavy=other == "heavy") == other
        release.set()
        await asyncio.gather(*full)

    run(main())


def test_a_lane_serves_in_order_so_nobody_starves():
    async def main():
        lanes, order = TwoLanes(1, 1), []

        async def job(number):
            async def work(lane):
                order.append(number)
                await turns(2)

            await lanes.run(work, heavy=number % 2 == 0)

        await asyncio.gather(*(job(number) for number in range(40)))
        assert [n for n in order if n % 2] == list(range(1, 40, 2))
        assert [n for n in order if n % 2 == 0] == list(range(0, 40, 2))

    run(main())


def test_a_job_gives_its_light_slot_back_before_it_waits_for_a_heavy_one():
    async def main():
        lanes, release = TwoLanes(light=1, heavy=1), asyncio.Event()
        heavy = asyncio.create_task(lanes.run(lambda lane: release.wait(), heavy=True))
        await turns()

        async def surprise(lane):
            if lane == "light":
                raise TooHeavy
            return "done in the end"

        moved = asyncio.create_task(lanes.run(surprise))
        await turns()
        assert not moved.done() and lanes.escalated == 1
        assert await lanes.run(lambda lane: asyncio.sleep(0, lane)) == "light"
        release.set()
        await heavy
        assert await moved == "done in the end"

    run(main())


def test_a_job_is_repeated_once_at_most_and_other_errors_not_at_all():
    async def main():
        lanes, tried = TwoLanes(1, 1), []

        async def always(lane):
            tried.append(lane)
            raise TooHeavy(lane)

        async def broken(lane):
            tried.append(lane)
            raise LookupError(lane)

        with pytest.raises(TooHeavy, match="heavy"):
            await lanes.run(always)
        assert tried == ["light", "heavy"]
        with pytest.raises(LookupError, match="light"):
            await lanes.run(broken)
        assert tried == ["light", "heavy", "light"]
        assert await lanes.run(lambda lane: asyncio.sleep(0, 1)) == 1  # the slots are back
        assert await lanes.run(lambda lane: asyncio.sleep(0, 1), heavy=True) == 1

    run(main())


def test_cancelled_jobs_give_their_slots_back():
    async def main():
        lanes = TwoLanes(2, 1)
        for heavy in (False, True):
            jobs = [
                asyncio.create_task(lanes.run(lambda lane: asyncio.Event().wait(), heavy=heavy))
                for _ in range(6)
            ]
            await turns()
            for job in jobs:  # some run, some wait
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            assert all(job.cancelled() for job in jobs)
            assert await lanes.run(lambda lane: asyncio.sleep(0, "ok"), heavy=heavy) == "ok"

    run(main())


@pytest.mark.parametrize("limits", [(0, 1), (1, 0)])
def test_an_empty_lane_is_refused(limits):
    with pytest.raises(ValueError, match="at least 1"):
        TwoLanes(*limits)
