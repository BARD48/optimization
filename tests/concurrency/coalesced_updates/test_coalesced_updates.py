import asyncio
import logging
import random
import sys
from itertools import pairwise

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.coalesced_updates import Coalescer


def run(main):
    return run_virtual(main, strict=True)


def make(deliver, interval, **options):
    return Coalescer(deliver, interval=interval, clock=asyncio.get_running_loop().time, **options)


@pytest.mark.parametrize("seed", range(6))
def test_random_bursts_keep_the_interval_and_end_with_the_last_state(seed):
    async def main():
        pick, now = random.Random(seed), asyncio.get_running_loop().time
        starts, seen, busy = [], [], False

        async def deliver(state):
            nonlocal busy
            assert not busy
            busy = True
            starts.append(now())
            seen.append(state)
            await asyncio.sleep(pick.choice((0, 0, 0.5, 3)))
            busy = False
            if pick.random() < 0.2:
                raise OSError(state)

        async with make(deliver, 1.0, on_error=lambda _: None) as updates:
            for number in range(150):
                updates.update(number)
                await asyncio.sleep(pick.choice((0, 0, 0.01, 0.3, 4)))
        assert seen == sorted(set(seen)) and seen[-1] == 149
        assert len(seen) < 150
        assert all(later - earlier >= 1.0 - 1e-6 for earlier, later in pairwise(starts))

    run(main())


def test_the_first_update_does_not_wait_and_the_latest_wins():
    async def main():
        log, now = [], asyncio.get_running_loop().time
        started = now()

        async def deliver(state):
            log.append((state, round(now() - started, 3)))

        updates = make(deliver, 10)
        updates.update("a")
        await asyncio.sleep(1)
        for state in "bcd":
            updates.update(state)
            await asyncio.sleep(1)
        assert log == [("a", 0)]
        await asyncio.sleep(100)
        assert log == [("a", 0), ("d", 10)]
        updates.update("e")  # long after the interval: at once again
        await asyncio.sleep(0)
        assert log[-1] == ("e", 104)
        await updates.aclose()

    run(main())


def test_an_update_during_a_delivery_is_not_lost():
    async def main():
        log = []

        async def deliver(state):
            log.append(state)
            await asyncio.sleep(5)
            if state == 1:
                updates.update("from inside")

        updates = make(deliver, 1)
        updates.update(1)
        await asyncio.sleep(2)
        updates.update(2)
        await updates_quiet(updates)
        assert log == [1, "from inside"]
        await updates.aclose()

    async def updates_quiet(updates):
        while not updates._worker.done():
            await asyncio.sleep(1)

    run(main())


def test_an_error_does_not_stop_later_deliveries(caplog):
    async def main():
        log = []

        async def deliver(state):
            log.append(state)
            raise ConnectionError(f"away {state}")

        async with make(deliver, 1) as updates:
            for state in range(3):
                updates.update(state)
                await asyncio.sleep(2)
        assert log == [0, 1, 2]

    with caplog.at_level(logging.ERROR):
        run(main())
    assert [str(record.exc_info[1]) for record in caplog.records] == ["away 0", "away 1", "away 2"]


def test_closing_delivers_the_last_state_within_the_interval():
    async def main():
        log, now = [], asyncio.get_running_loop().time
        started = now()

        async def deliver(state):
            log.append((state, round(now() - started, 3)))

        updates = make(deliver, 10)
        updates.update("a")
        await asyncio.sleep(3)
        updates.update("b")
        await updates.aclose()
        assert log == [("a", 0), ("b", 10)]
        with pytest.raises(RuntimeError, match="closed"):
            updates.update("c")
        await updates.aclose()

    run(main())


@pytest.mark.parametrize("times", [1, 2])
def test_a_cancelled_close_leaves_no_task(times):
    async def main():
        log = []

        async def deliver(state):
            try:
                await asyncio.sleep(100)
            finally:
                await asyncio.sleep(1)
                log.append(state)

        updates = make(deliver, 10)
        updates.update("a")
        closing = asyncio.create_task(updates.aclose())
        for _ in range(times):
            await asyncio.sleep(0.3)
            closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert log == ["a"]

    run(main())


def test_the_injected_clock_and_sleep_are_used():
    now, slept, log = 0.0, [], []

    async def sleep(seconds):
        nonlocal now
        slept.append(seconds)
        now += seconds

    async def deliver(state):
        log.append((state, now))

    async def main():
        updates = Coalescer(deliver, interval=60, clock=lambda: now, sleep=sleep)
        updates.update("a")
        await asyncio.sleep(0)
        updates.update("b")
        await updates.aclose()

    asyncio.run(main())
    assert log == [("a", 0.0), ("b", 60.0)] and slept == [60.0]


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_deliveries_that_end_while_update_runs():
    async def main():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        log = []

        async def deliver(state):
            log.append(state)

        async with make(deliver, 0) as updates:
            for state in range(4):
                updates.update(state)
        assert log == [0, 1, 2, 3]

    run(main())


def test_wrong_arguments_and_a_close_without_any_update():
    with pytest.raises(ValueError, match="interval"):
        Coalescer(print, interval=-1)

    async def main():
        async with Coalescer(print, interval=1):
            await asyncio.sleep(0)

    run(main())
