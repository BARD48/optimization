import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.rate_window import MinuteQuota, QuotaRefused


def run(main):
    return run_virtual(main, strict=True)


def make(quota, **options):
    return MinuteQuota(quota, clock=asyncio.get_running_loop().time, **options)


def most_in_any_window(starts, window):
    """The largest number of starts in a half-open stretch of ``window`` seconds."""
    return max(
        sum(1 for other in starts[at:] if other < start + window - 1e-6)
        for at, start in enumerate(starts)
    )


@pytest.mark.parametrize("seed", range(6))
def test_never_more_than_the_quota_in_any_window(seed):
    pick = random.Random(seed)
    quota, window = pick.randint(1, 7), pick.choice((1.0, 10.0, 60.0))

    async def main():
        gate = make(quota, window=window, max_refusals=100)
        now = asyncio.get_running_loop().time
        starts = {"a": [], "b": [], "c": []}

        async def one(target, delay):
            await asyncio.sleep(delay)

            async def send():
                starts[target].append(now())
                await asyncio.sleep(pick.random() * window)
                if pick.random() < 0.15:
                    raise QuotaRefused(pick.choice((None, 0.0, pick.random() * window)))
                return target

            return await gate.call(target, send)

        tasks = [
            asyncio.create_task(one(pick.choice("abc"), pick.random() * 5 * window))
            for _ in range(120)
        ]
        for task in pick.sample(tasks, 30):
            await asyncio.sleep(pick.random() * window / 4)
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        assert all(r in starts or isinstance(r, asyncio.CancelledError) for r in results)
        return starts

    for target, times in run(main()).items():
        assert times == sorted(times)
        assert most_in_any_window(times, window) <= quota, target


def test_a_full_window_is_used_and_the_order_is_kept():
    async def main():
        gate, log = make(3, window=10), []
        started = asyncio.get_running_loop().time()

        async def send(number):
            log.append((number, asyncio.get_running_loop().time() - started))

        await asyncio.gather(*(gate.call("x", lambda n=n: send(n)) for n in range(8)))
        assert [number for number, _ in log] == list(range(8))
        assert [at for _, at in log] == pytest.approx([0, 0, 0, 10, 10, 10, 20, 20])

    run(main())


def test_a_refused_call_keeps_its_place_and_pauses_only_its_target():
    async def main():
        gate, log = make(100), []
        started = asyncio.get_running_loop().time()

        async def send(target, number):
            log.append((target, number, round(asyncio.get_running_loop().time() - started)))
            await asyncio.sleep(1)
            if len([1 for entry in log if entry[:2] == ("x", 0)]) == 1 and number == 0:
                raise QuotaRefused(20)

        async def late(target, number, delay):
            await asyncio.sleep(delay)
            await gate.call(target, lambda: send(target, number))

        await asyncio.gather(
            late("x", 0, 0), late("x", 1, 2), late("x", 2, 3), late("y", 5, 4), late("y", 6, 5)
        )
        # call 0 is repeated first, although 1 and 2 were already waiting; y did not wait at all
        first = [("x", 0, 0), ("y", 5, 4), ("y", 6, 5)]
        assert log == [*first, ("x", 0, 21), ("x", 1, 21), ("x", 2, 21)]

    run(main())


def test_an_older_call_passes_the_first_in_line_while_that_one_sleeps():
    async def main():
        gate, log = make(1, window=10), []

        async def send(number):
            log.append(number)
            await asyncio.sleep(5)
            if log == [0, 1][: len(log)] and number == 0:
                raise QuotaRefused(0)

        await asyncio.gather(*(gate.call("x", lambda n=n: send(n)) for n in range(4)))
        assert log == [0, 0, 1, 2, 3]

    run(main())


def test_a_refusal_without_a_hint_waits_a_whole_window():
    async def main():
        gate, times = make(5, window=30), []

        async def send():
            times.append(asyncio.get_running_loop().time())
            if len(times) == 1:
                raise QuotaRefused

        await gate.call("x", send)
        assert times[1] - times[0] == pytest.approx(30)

    run(main())


def test_endless_refusals_and_other_errors_reach_the_caller():
    async def main():
        gate, sent = make(100, max_refusals=2), []

        async def refuse():
            sent.append(1)
            raise QuotaRefused(1)

        with pytest.raises(QuotaRefused) as caught:
            await gate.call("x", refuse)
        assert len(sent) == 3 and caught.value.retry_after == 1

        async def broken():
            sent.append(1)
            raise OSError("away")

        with pytest.raises(OSError, match="away"):
            await gate.call("x", broken)
        assert len(sent) == 4

    run(main())


def test_cancelled_waiters_use_nothing_and_the_next_moves_up():
    async def main():
        gate, log = make(1, window=10), []
        started = asyncio.get_running_loop().time()

        async def send(number):
            log.append((number, round(asyncio.get_running_loop().time() - started)))

        tasks = [asyncio.create_task(gate.call("x", lambda n=n: send(n))) for n in range(5)]
        await asyncio.sleep(3)
        tasks[1].cancel()  # the one that watches the clock
        tasks[3].cancel()  # one in the middle
        await asyncio.gather(*tasks, return_exceptions=True)
        assert log == [(0, 0), (2, 10), (4, 20)]

    run(main())


def test_idle_targets_are_forgotten_and_busy_ones_are_not():
    async def main():
        gate = make(1, window=10)

        async def nothing():
            return None

        for number in range(1000):
            await gate.call(number, nothing)
            await asyncio.sleep(1)
        assert len(gate._lanes) <= 80

        async def refused_late():
            await asyncio.sleep(3)
            raise QuotaRefused(50)

        # A pause that is learned while the table is tidied must not get lost.
        gate = make(1, window=1, max_refusals=0)
        slow = asyncio.create_task(gate.call("slow", refused_late))
        await asyncio.sleep(2)
        for number in range(200):
            await gate.call(number, nothing)
        with pytest.raises(QuotaRefused):
            await slow
        before = asyncio.get_running_loop().time()
        await gate.call("slow", nothing)
        assert asyncio.get_running_loop().time() - before == pytest.approx(50)

    run(main())


def test_the_injected_clock_and_sleep_are_used():
    now, slept = 100.0, []

    async def sleep(seconds):
        nonlocal now
        slept.append(seconds)
        now += seconds

    async def main():
        gate = MinuteQuota(2, window=60, clock=lambda: now, sleep=sleep)

        async def send():
            return now

        return [await gate.call("x", send) for _ in range(5)]

    assert asyncio.run(main()) == [100, 100, 160, 160, 220]
    assert slept == [60, 60]


def test_wrong_arguments():
    for wrong in ({"quota": 0}, {"quota": 1, "window": 0}, {"quota": 1, "max_refusals": -1}):
        with pytest.raises(ValueError, match="must hold"):
            MinuteQuota(**wrong)


def test_virtual_time_waits_for_nothing_and_notices_a_deadlock():
    async def day():
        started = asyncio.get_running_loop().time()
        await asyncio.sleep(86400)
        return asyncio.get_running_loop().time() - started

    assert run(day()) == pytest.approx(86400)

    async def stuck():
        await asyncio.Event().wait()

    with pytest.raises(RuntimeError, match="no timer is left"):
        run(stuck())

    async def leaves_a_task():
        leaves_a_task.kept = asyncio.create_task(asyncio.sleep(5))

    with pytest.raises(AssertionError, match="left behind"):
        run(leaves_a_task())
