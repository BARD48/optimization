import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.adaptive_limit import AdaptiveLimit, LimitControl


def run(main):
    return run_virtual(main, strict=True)


def test_it_rises_by_one_for_each_round_of_good_calls():
    control = LimitControl(10)
    for _ in range(11):
        control.signal(False, binding=True, now=0)
    assert control.limit == 11


def test_it_does_not_rise_while_nobody_reaches_it():
    control = LimitControl(10)
    for _ in range(1000):
        assert control.signal(False, binding=False, now=0) == 10


def test_one_decrease_for_each_window():
    control = LimitControl(64, window=5)
    assert [control.signal(True, binding=True, now=t) for t in (0, 1, 4.9)] == [32, 32, 32]
    assert control.signal(True, binding=True, now=5) == 16
    assert control.signal(True, binding=False, now=10) == 8


def test_no_signal_changes_nothing_at_all():
    control = LimitControl(10)
    for now in range(100):
        assert control.signal(None, binding=True, now=now) == 10
    # not even the window: the next overload counts
    assert control.signal(True, binding=True, now=0) == 5


@pytest.mark.parametrize("seed", range(5))
def test_random_signals_never_leave_the_range(seed):
    pick = random.Random(seed)
    control = LimitControl(5, floor=3, ceiling=20, increase=3, decrease=0.3, window=0.5)
    now, seen = 0.0, set()
    for _ in range(5000):
        now += pick.random() / 10
        good = pick.random() < (0.999 if int(now) % 100 < 50 else 0.5)
        before = control.limit
        after = control.signal(not good, binding=pick.random() < 0.8, now=now)
        assert 3 <= after <= 20 and (after >= before if good else after <= before)
        seen.add(after)
    assert {3, 20} <= seen


def test_the_gate_keeps_the_limit_and_the_order():
    async def main():
        gate = AdaptiveLimit(LimitControl(3, ceiling=3))
        order, running, peak = [], 0, 0

        async def one(number):
            nonlocal running, peak
            async with gate.slot():
                order.append(number)
                running += 1
                peak = max(peak, running)
                await asyncio.sleep(1 + number % 2)
                running -= 1

        await asyncio.gather(*(one(number) for number in range(20)))
        assert order == list(range(20)) and peak == 3 and gate.running == 0

    run(main())


def test_after_a_decrease_nobody_enters_before_enough_have_left():
    async def main():
        clock = asyncio.get_running_loop().time
        gate = AdaptiveLimit(LimitControl(8, window=100), clock=clock)
        entered_with = []

        async def one(number):
            async with gate.slot() as slot:
                entered_with.append((gate.running, gate.limit))
                await asyncio.sleep(1 + number)
                slot.overloaded = number == 0 or None

        await asyncio.gather(*(one(number) for number in range(16)))
        assert gate.limit == 4
        assert all(running <= limit for running, limit in entered_with)
        assert max(running for running, limit in entered_with if limit == 4) == 4

    run(main())


def test_a_rise_lets_waiting_calls_in():
    async def main():
        gate = AdaptiveLimit(LimitControl(1, ceiling=4))
        peak = 0

        async def one():
            nonlocal peak
            async with gate.slot() as slot:
                peak = max(peak, gate.running)
                await asyncio.sleep(1)
                slot.overloaded = False

        await asyncio.gather(*(one() for _ in range(30)))
        assert gate.limit == peak == 4

    run(main())


def test_errors_are_neutral_and_free_the_place():
    async def main():
        gate = AdaptiveLimit(LimitControl(2))
        for _ in range(5):
            with pytest.raises(OSError, match="broken"):
                async with gate.slot():
                    raise OSError("broken")
        assert gate.running == 0 and gate.limit == 2

    run(main())


def test_cancelled_waiters_take_no_place_with_them():
    async def main():
        pick = random.Random(3)
        gate = AdaptiveLimit(LimitControl(2, ceiling=2))
        done = []

        async def one(number):
            async with gate.slot():
                await asyncio.sleep(pick.randrange(3))
                done.append(number)

        tasks = [asyncio.create_task(one(number)) for number in range(200)]
        while not all(task.done() for task in tasks):
            pick.choice(tasks).cancel()
            await asyncio.sleep(pick.choice((0, 0, 1)))
        cancelled = sum(task.cancelled() for task in tasks)
        assert cancelled and len(done) == 200 - cancelled
        assert gate.running == 0
        async with gate.slot(), gate.slot():
            assert gate.running == 2

    run(main())


def test_a_place_that_comes_together_with_a_cancellation_is_passed_on():
    async def main():
        gate = AdaptiveLimit(LimitControl(1, ceiling=1))
        leave = asyncio.Event()

        async def hold():
            async with gate.slot():
                await leave.wait()

        async def enter():
            async with gate.slot():
                return "in"

        holder = asyncio.create_task(hold())
        await asyncio.sleep(0)
        first, second = asyncio.create_task(enter()), asyncio.create_task(enter())
        await asyncio.sleep(0)
        leave.set()
        await asyncio.sleep(0)  # the first waiter has been given the place, but has not run yet
        first.cancel()
        assert await asyncio.wait_for(second, 1) == "in"
        assert first.cancelled() and holder.done() and gate.running == 0

    run(main())


def test_wrong_arguments():
    for wrong in (
        {"start": 0},
        {"start": 5, "floor": 6},
        {"start": 5, "ceiling": 4},
        {"start": 5, "increase": 0},
        {"start": 5, "decrease": 1},
        {"start": 5, "window": -1},
    ):
        with pytest.raises(ValueError, match="must hold"):
            LimitControl(**wrong)
