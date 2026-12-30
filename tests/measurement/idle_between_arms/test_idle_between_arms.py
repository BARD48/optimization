import asyncio
import math

import pytest

from velopt.measurement.idle_between_arms import (
    StillBusy,
    wait_until_idle,
    wait_until_idle_async,
)
from velopt.measurement.idle_between_arms.baseline import pause_between_arms
from velopt.measurement.idle_between_arms.benchmark import SUITE


class Time:
    """A clock that only moves when somebody sleeps."""

    def __init__(self):
        self.now = 0.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def script(time, values):
    """A probe that plays back values, one for each look, and stays at the last one."""
    left = list(values)

    def probe():
        value = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(value, Exception):
            raise value
        return value

    return probe


def wait(probes, time=None, **options):
    time = time or Time()
    return wait_until_idle(probes, clock=time.clock, sleep=time.sleep, **options)


def test_an_idle_system_is_looked_at_several_times():
    looks = []
    seconds = wait({"queue": lambda: looks.append(1) or 0}, checks=4, interval=2.0)
    assert len(looks) == 4 and seconds == 6.0


def test_the_wait_lasts_until_the_work_is_done():
    time = Time()
    seconds = wait({"queue": lambda: max(0, 5 - time.now)}, time, checks=3, interval=1.0)
    assert seconds == 7.0  # empty at 5, and still at 6 and 7


def test_work_that_comes_back_starts_the_count_again():
    time = Time()
    probe = script(time, [3, 0, 0, 1, 0, 0, 0])
    assert wait({"queue": probe}, time, checks=3, interval=1.0) == 6.0


def test_a_hand_over_between_two_queues_is_not_taken_for_idle():
    time = Time()
    probes = {"first": script(time, [1, 0, 0, 0]), "second": script(time, [0, 0, 2, 1, 0, 0, 0])}
    assert wait(probes, time, checks=3, interval=1.0) == 6.0


def test_the_error_names_what_is_busy():
    time = Time()
    with pytest.raises(StillBusy, match=r"after 10.0 s still busy: jobs \(7\)") as caught:
        wait({"jobs": lambda: 7, "tasks": lambda: 0}, time, interval=1.0, timeout=10)
    assert caught.value.busy == {"jobs": 7}
    assert isinstance(caught.value, TimeoutError)


def test_a_probe_that_fails_is_busy_and_not_idle():
    time = Time()
    with pytest.raises(StillBusy, match="unreadable") as caught:
        wait({"jobs": script(time, [OSError("gone")])}, time, interval=1.0, timeout=3)
    assert caught.value.busy == {"jobs": None}
    assert wait({"jobs": script(time, [OSError("once"), 0])}, time, checks=2, interval=1.0) == 2.0


def test_not_a_number_is_not_idle():
    with pytest.raises(StillBusy):
        wait({"jobs": lambda: math.nan}, interval=1.0, timeout=2)


def test_flapping_that_never_rests_long_enough_is_an_error():
    time, turn = Time(), iter(range(10**6))
    with pytest.raises(StillBusy):
        wait({"jobs": lambda: next(turn) % 3 == 0}, time, checks=3, interval=1.0, timeout=20)


@pytest.mark.parametrize(
    "options", [{"checks": 0}, {"interval": -1}, {"timeout": 0}, {"timeout": math.nan}]
)
def test_impossible_limits_are_refused(options):
    with pytest.raises(ValueError, match="checks"):
        wait({"jobs": lambda: 0}, **options)


def test_without_probes_nothing_is_idle():
    with pytest.raises(ValueError, match="without probes"):
        wait({})


def test_tasks_of_the_same_loop_can_finish_while_it_waits():
    async def run():
        release, left = asyncio.Event(), 3
        looks = 0

        async def job():
            nonlocal left
            await release.wait()
            left -= 1

        def probe():
            nonlocal looks
            looks += 1
            if looks == 5:
                release.set()
            return left

        jobs = [asyncio.create_task(job()) for _ in range(3)]
        await wait_until_idle_async({"jobs": probe}, interval=0)
        assert left == 0
        await asyncio.gather(*jobs)

    asyncio.run(asyncio.wait_for(run(), 10))


def test_the_async_wait_can_be_cancelled():
    async def run():
        before = asyncio.all_tasks()
        looked = asyncio.Event()

        def probe():
            looked.set()
            return 1

        waiting = asyncio.create_task(wait_until_idle_async({"jobs": probe}, interval=60))
        await looked.wait()
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        assert asyncio.all_tasks() == before

    asyncio.run(asyncio.wait_for(run(), 10))


def test_the_async_wait_has_the_same_limits():
    async def run():
        time = Time()

        async def sleep(seconds):
            time.sleep(seconds)

        with pytest.raises(StillBusy):
            await wait_until_idle_async(
                {"jobs": lambda: 1}, interval=1, timeout=5, clock=time.clock, sleep=sleep
            )
        assert time.now == 5

    asyncio.run(asyncio.wait_for(run(), 10))


def test_a_fixed_pause_charges_work_to_the_wrong_arm():
    slept = []
    assert pause_between_arms(0.5, sleep=slept.append) == 0.5 and slept == [0.5]
    arms = SUITE.datasets["small"]()
    fixed, idle = (variant.run(arms) for variant in SUITE.variants)
    assert SUITE.equivalent(fixed, idle)
    assert fixed.misplaced > 0.05 and idle.misplaced == pytest.approx(0, abs=1e-9)
