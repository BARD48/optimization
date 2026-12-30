import asyncio
import random
import threading
import time
from itertools import pairwise

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.host_spacing import PerKeySpacing


def run(main):
    return run_virtual(main, strict=True)


def make(gap):
    return PerKeySpacing(gap, clock=asyncio.get_running_loop().time)


@pytest.mark.parametrize("seed", range(4))
def test_the_gap_holds_for_each_key_whatever_happens(seed):
    async def main():
        pick, spacing = random.Random(seed), make(2.0)
        now, uses = asyncio.get_running_loop().time, {}

        async def use(key, delay):
            await asyncio.sleep(delay)
            await spacing.wait(key)
            uses.setdefault(key, []).append(now())

        tasks = [
            asyncio.create_task(use(pick.randrange(8), pick.random() * 40)) for _ in range(200)
        ]
        for task in pick.sample(tasks, 60):
            await asyncio.sleep(pick.random())
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        assert sum(map(len, uses.values())) == sum(not task.cancelled() for task in tasks)
        for times in uses.values():
            assert all(later - earlier >= 2.0 - 1e-6 for earlier, later in pairwise(times))

    run(main())


def test_keys_do_not_wait_for_each_other_and_a_key_keeps_its_order():
    async def main():
        spacing, now, log = make(5.0), asyncio.get_running_loop().time, []
        started = now()

        async def use(key, number):
            await spacing.wait(key)
            log.append((round(now() - started), key, number))

        await asyncio.gather(*(use(key, n) for n in range(3) for key in "ab"))
        assert sorted(log) == [(at * 5, key, at) for at in range(3) for key in "ab"]

    run(main())


def test_after_a_rest_there_is_no_wait_and_no_saved_up_burst():
    async def main():
        spacing, now = make(1.0), asyncio.get_running_loop().time
        await spacing.wait("a")
        await asyncio.sleep(100)
        before = now()
        await spacing.wait("a")
        assert now() == before
        await spacing.wait("a")
        assert now() - before == pytest.approx(1.0)

    run(main())


def test_a_cancelled_wait_gives_its_moment_back_only_if_it_is_the_last():
    async def main():
        spacing, now = make(10.0), asyncio.get_running_loop().time
        started = now()
        await spacing.wait("a")
        second, third = (asyncio.create_task(spacing.wait("a")) for _ in range(2))
        await asyncio.sleep(1)
        third.cancel()
        await asyncio.wait({third})
        fourth = asyncio.create_task(spacing.wait("a"))
        await asyncio.sleep(0)
        second.cancel()
        await asyncio.wait({second})
        await fourth  # its place stays at 20: moving it to 10 could not be done safely
        assert now() - started == pytest.approx(20)
        await spacing.wait("a")
        assert now() - started == pytest.approx(30)

    run(main())


def test_the_table_does_not_grow_with_the_keys_ever_seen():
    now = 0.0
    spacing = PerKeySpacing(1.0, clock=lambda: now)
    for number in range(20_000):
        now += 0.01
        assert spacing.reserve(number) == now
        assert len(spacing) <= 400
    assert spacing.reserve(19_999) == now + 1.0  # one that is still in its gap was not forgotten


def test_busy_keys_survive_the_tidying():
    now = 0.0
    spacing = PerKeySpacing(100.0, clock=lambda: now)
    for number in range(1000):
        spacing.reserve(number)
    assert [spacing.reserve(number) for number in range(1000)] == [100.0] * 1000


def test_threads_keep_the_gap_too():
    spacing, uses, together = PerKeySpacing(0.01), {"a": [], "b": []}, threading.Barrier(8)

    def use(key):
        together.wait(5)
        for _ in range(3):
            spacing.wait_blocking(key)
            uses[key].append(time.monotonic())

    threads = [threading.Thread(target=use, args=("ab"[n % 2],)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    for times in uses.values():
        # A thread may be held up after its moment, so only the whole stretch is certain.
        assert len(times) == 12 and max(times) - min(times) >= 0.01 * 10


def test_threads_never_reserve_the_same_moment():
    spacing, taken = PerKeySpacing(1.0, clock=lambda: 0.0), []

    def reserve():
        taken.extend([spacing.reserve("a") for _ in range(200)])

    threads = [threading.Thread(target=reserve) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert sorted(taken) == [float(number) for number in range(1200)]


def test_wrong_arguments():
    for gap in (0, -1):
        with pytest.raises(ValueError, match="gap"):
            PerKeySpacing(gap)
