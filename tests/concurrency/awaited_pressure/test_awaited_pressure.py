import asyncio
import random
import threading
from contextlib import ExitStack

import pytest

from velopt.concurrency.awaited_pressure import WaitLedger, background_work


def counts(ledger):
    return ledger.awaited, ledger.unawaited


def test_the_two_kinds_are_counted_apart():
    ledger = WaitLedger()
    with ledger.waiting():
        assert counts(ledger) == (1, 0)
        with background_work():
            assert counts(ledger) == (1, 0)  # nothing waits yet because of the block itself
            with ledger.waiting(), ledger.waiting():
                assert counts(ledger) == (1, 2)
            assert counts(ledger) == (1, 0)
        with ledger.waiting():
            assert counts(ledger) == (2, 0)
    assert counts(ledger) == (0, 0)


def test_the_flag_decides_for_one_wait():
    ledger = WaitLedger()
    with ledger.waiting(awaited=False):
        assert counts(ledger) == (0, 1)
    with background_work() as work, ledger.waiting(awaited=True):
        assert counts(ledger) == (1, 0)
        with ledger.waiting(awaited=False):
            work.promote()  # does not concern waits that were decided by the flag
            assert counts(ledger) == (1, 1)
    assert counts(ledger) == (0, 0)


def test_a_promotion_moves_present_and_future_waits_in_all_ledgers():
    quota, pool = WaitLedger(), WaitLedger()
    with background_work() as work, quota.waiting():
        with quota.waiting(), pool.waiting():
            with background_work(), pool.waiting():
                assert counts(quota) == (0, 2) and counts(pool) == (0, 2)
                work.promote()
                work.promote()
                assert work.awaited
                assert counts(quota) == (2, 0) and counts(pool) == (1, 1)  # not the other work
            assert counts(pool) == (1, 0)
        with pool.waiting():
            assert counts(pool) == (1, 0)
        assert counts(quota) == (1, 0) and counts(pool) == (0, 0)
    assert counts(quota) == (0, 0)
    work.promote()
    assert counts(quota) == (0, 0)


def test_tasks_and_threads_inherit_the_mark_and_share_the_promotion():
    async def main():
        ledger, enter, leave = WaitLedger(), asyncio.Event(), threading.Event()
        loop = asyncio.get_running_loop()

        def blocking():
            with ledger.waiting():
                loop.call_soon_threadsafe(enter.set)
                assert leave.wait(5)

        async def waiter():
            with ledger.waiting():
                await asyncio.Event().wait()

        with background_work() as work:
            thread = asyncio.create_task(asyncio.to_thread(blocking))
            tasks = [asyncio.create_task(waiter()) for _ in range(3)]
        outside = asyncio.create_task(waiter())
        await asyncio.wait_for(enter.wait(), 5)
        await asyncio.sleep(0)
        assert counts(ledger) == (1, 4)
        work.promote()
        assert counts(ledger) == (5, 0)
        tasks[0].cancel()
        await asyncio.wait([tasks[0]])
        assert counts(ledger) == (4, 0)
        leave.set()
        await thread
        for task in [*tasks, outside]:
            task.cancel()
        await asyncio.wait([*tasks, outside])
        assert counts(ledger) == (0, 0)

    asyncio.run(main())


@pytest.mark.parametrize("awaited", [True, False, None])
def test_errors_and_cancellation_take_the_wait_off(awaited):
    async def main():
        ledger = WaitLedger()

        async def wait(error):
            with background_work(), ledger.waiting(awaited=awaited):
                if error:
                    raise OSError
                await asyncio.Event().wait()

        broken = await asyncio.gather(wait(True), return_exceptions=True)
        assert isinstance(broken[0], OSError) and counts(ledger) == (0, 0)
        task = asyncio.create_task(wait(False))
        await asyncio.sleep(0)
        assert sum(counts(ledger)) == 1
        task.cancel()
        await asyncio.wait([task])
        assert counts(ledger) == (0, 0)

    asyncio.run(main())


def test_bulk_work_that_yields_does_not_hold_itself_up():
    """With one counter the second worker would see the first one waiting, and never begin."""

    async def main():
        ledger, quota = WaitLedger(), asyncio.Semaphore(0)

        async def bulk():
            with background_work():
                while ledger.awaited:
                    await asyncio.sleep(0)
                with ledger.waiting():
                    await quota.acquire()

        workers = [asyncio.create_task(bulk()) for _ in range(5)]
        await asyncio.sleep(0)
        assert counts(ledger) == (0, 5)
        with ledger.waiting():
            held_up = asyncio.create_task(bulk())
            for _ in range(20):
                await asyncio.sleep(0)
            assert counts(ledger) == (1, 5)
        for _ in range(5):
            await asyncio.sleep(0)
        assert counts(ledger) == (0, 6)
        for _ in range(6):
            quota.release()
        await asyncio.wait_for(asyncio.gather(*workers, held_up), 5)
        assert counts(ledger) == (0, 0)

    asyncio.run(main())


def test_random_waits_and_promotions_against_a_literal_count():
    pick, ledger = random.Random(4), WaitLedger()
    with ExitStack() as everything:
        works = [everything.enter_context(background_work())]
        open_waits = []
        for _ in range(3000):
            action = pick.random()
            if action < 0.5:
                flag = pick.choice([None, None, True, False])
                block = ledger.waiting(awaited=flag)
                block.__enter__()
                open_waits.append((block, flag, works[-1]))
            elif action < 0.97 and open_waits:
                open_waits.pop(pick.randrange(len(open_waits)))[0].__exit__(None, None, None)
            elif action > 0.99:
                pick.choice(works).promote()
                works.append(everything.enter_context(background_work()))
            expected = sum(
                flag is True or (flag is None and work.awaited) for _, flag, work in open_waits
            )
            assert counts(ledger) == (expected, len(open_waits) - expected)
        for block, _, _ in open_waits:
            block.__exit__(None, None, None)
    assert counts(ledger) == (0, 0) and not any(work._waits for work in works)


def test_many_threads_and_promotions():
    ledger, start = WaitLedger(), threading.Barrier(8)

    def work(number):
        start.wait(5)
        for step in range(400):
            with background_work() as own, ledger.waiting():
                if (step + number) % 3 == 0:
                    own.promote()

    threads = [threading.Thread(target=work, args=(number,)) for number in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert counts(ledger) == (0, 0)
