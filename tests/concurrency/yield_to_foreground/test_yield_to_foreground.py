import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.yield_to_foreground import ForegroundAware


def run(main):
    return run_virtual(main, strict=True)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def live(limits, count):
    for _ in range(count):
        with limits.foreground():
            pass


def test_full_when_idle_and_the_floor_when_busy():
    clock = Clock()
    limits = ForegroundAware(10, floor=2, busy=8, window=10, clock=clock)
    assert limits.allowance() == 10
    seen = []
    for _ in range(12):
        live(limits, 1)
        seen.append(limits.allowance())
    assert seen == [9, 8, 7, 6, 5, 4, 3, 2, 2, 2, 2, 2]


def test_calls_that_are_still_running_count_however_long_they_take():
    clock = Clock()
    limits = ForegroundAware(4, busy=1, window=10, settle=0, clock=clock)
    with limits.foreground():
        clock.now = 1000
        assert limits.allowance() == 1
    assert limits.allowance() == 1
    clock.now = 1009.9
    assert limits.allowance() == 1
    clock.now = 1010
    assert limits.allowance() == 4


def test_it_falls_at_once_and_rises_only_after_a_while():
    clock = Clock()
    limits = ForegroundAware(8, busy=1, window=1, settle=5, clock=clock)
    limits.allowance()
    live(limits, 1)
    seen = {}
    for clock.now in range(9):
        seen[clock.now] = limits.allowance()
    # the call is forgotten at 1; the last moment at which the low number was needed was 0
    assert seen == {0: 1, 1: 1, 2: 1, 3: 1, 4: 1, 5: 8, 6: 8, 7: 8, 8: 8}


def test_a_rhythm_shorter_than_the_delay_keeps_it_down():
    clock = Clock()
    limits = ForegroundAware(8, busy=1, window=1, settle=5, clock=clock)
    seen = set()
    for clock.now in range(100):
        if clock.now % 4 == 0:
            live(limits, 1)
        seen.add(limits.allowance())
    assert seen == {1}


def test_after_a_long_quiet_time_the_first_look_finds_all_slots():
    clock = Clock()
    limits = ForegroundAware(8, busy=2, window=5, settle=5, clock=clock)
    live(limits, 2)
    assert limits.allowance() == 1
    clock.now = 3600
    assert limits.allowance() == 8


def test_the_stricter_of_foreground_and_pressure_counts():
    clock, reading = Clock(), [0.0]
    limits = ForegroundAware(
        10, floor=1, busy=10, settle=0, pressure=lambda: reading[0], clock=clock
    )
    seen = []
    for reading[0] in (0, 0.5, 1, 7, -3):
        seen.append(limits.allowance())
    assert seen == [10, 5, 1, 1, 10]
    live(limits, 5)
    seen = []
    for reading[0] in (0, 0.2, 0.9):
        seen.append(limits.allowance())
    assert seen == [5, 5, 1]


def _broken():
    raise OSError("no such file")


@pytest.mark.parametrize("gauge", [lambda: None, lambda: float("nan"), _broken])
def test_a_reading_that_is_not_known_is_neutral(gauge):
    clock = Clock()
    with_gauge = ForegroundAware(8, busy=4, pressure=gauge, clock=clock)
    without = ForegroundAware(8, busy=4, clock=clock)
    pick = random.Random(1)
    for looks in range(1, 200):
        clock.now += pick.random() * 5
        for limits in (with_gauge, without):
            live(limits, looks % 3)
        assert with_gauge.allowance() == without.allowance()
        assert with_gauge.unreadable == looks
    assert without.unreadable == 0


def test_only_new_starts_wait_and_the_floor_moves_on():
    async def main():
        loop = asyncio.get_running_loop()
        limits = ForegroundAware(5, busy=1, window=2, settle=1, clock=loop.time)
        order, over = [], []

        async def job(number):
            async with limits.background():
                order.append((number, round(loop.time() - 1000)))
                await asyncio.sleep(10)
                over.append(number)

        jobs = [asyncio.create_task(job(number)) for number in range(12)]
        await asyncio.sleep(5)
        assert limits.running == 5
        with limits.foreground():
            await asyncio.sleep(1)
            assert limits.running == 5 and over == []  # nobody was thrown out
            await asyncio.sleep(23)
            assert limits.running == 1
            assert [number for number, _ in order] == [0, 1, 2, 3, 4, 5, 6]
        await asyncio.gather(*jobs)
        assert [number for number, _ in order] == list(range(12)) == sorted(over)
        assert limits.running == 0

    run(main())


def test_waiting_work_starts_without_any_event_once_it_is_quiet():
    async def main():
        loop = asyncio.get_running_loop()
        limits = ForegroundAware(4, busy=1, window=3, settle=2, check_every=0.5, clock=loop.time)
        with limits.foreground():
            pass
        began = []

        async def job():
            async with limits.background():
                began.append(loop.time() - 1000)
                await asyncio.sleep(100)

        await asyncio.gather(*(job() for _ in range(4)))
        assert began[0] == 0 and all(3 <= at <= 5.6 for at in began[1:])

    run(main())


def test_one_look_at_a_time_however_many_wait():
    async def main():
        loop, looks = asyncio.get_running_loop(), 0

        def gauge():
            nonlocal looks
            looks += 1
            return 1.0

        limits = ForegroundAware(8, pressure=gauge, check_every=1, clock=loop.time)

        async def job(seconds):
            async with limits.background():
                await asyncio.sleep(seconds)

        first = asyncio.create_task(job(50))
        others = [asyncio.create_task(job(0)) for _ in range(100)]
        await asyncio.sleep(49.5)
        assert looks <= 52
        await asyncio.gather(first, *others)

    run(main())


def test_cancelled_waiters_and_errors_leave_nothing_behind():
    async def main():
        loop, pick = asyncio.get_running_loop(), random.Random(5)
        limits = ForegroundAware(3, busy=3, window=1, settle=1, clock=loop.time)
        peak = 0

        async def job():
            nonlocal peak
            async with limits.background():
                peak = max(peak, limits.running)
                await asyncio.sleep(pick.random() * 3)
                if pick.random() < 0.3:
                    raise OSError("broken")

        tasks = [asyncio.create_task(job()) for _ in range(200)]
        while not all(task.done() for task in tasks):
            pick.choice(tasks).cancel()
            live(limits, pick.randrange(2))
            await asyncio.sleep(pick.random())
        results = await asyncio.gather(*tasks, return_exceptions=True)
        assert {type(result) for result in results} == {
            asyncio.CancelledError,
            OSError,
            type(None),
        }
        assert limits.running == 0 and peak == 3
        async with asyncio.timeout(30), limits.background():
            assert limits.running == 1

    run(main())


@pytest.mark.parametrize(
    "arguments",
    [
        {"most": 0},
        {"most": 4, "floor": 0},
        {"most": 4, "floor": 5},
        {"most": 4, "busy": 0},
        {"most": 4, "window": 0},
        {"most": 4, "settle": -1},
        {"most": 4, "check_every": 0},
    ],
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must"):
        ForegroundAware(**arguments)
