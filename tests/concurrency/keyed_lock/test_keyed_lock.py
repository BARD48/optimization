import asyncio
import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.concurrency.keyed_lock import AsyncKeyedLock, KeyedLock

LIMIT = 5


def run(main):
    return asyncio.run(asyncio.wait_for(main, LIMIT))


async def turns(count):
    for _ in range(count):
        await asyncio.sleep(0)


def waiting(locks, key):
    return len(locks._lines[key])


def until_waiting(locks, key, count):
    """Wait, with a hard limit, until so many threads stand in line."""
    pause = threading.Event()
    for _ in range(LIMIT * 1000):
        if waiting(locks, key) == count:
            return
        pause.wait(0.001)
    raise AssertionError("the thread never got in line")


# Threads


def test_threads_never_share_a_key_and_the_table_ends_empty():
    locks, inside, most = KeyedLock(), dict.fromkeys(range(5), 0), 0

    def job(seed):
        nonlocal most
        pick = random.Random(seed)
        for _ in range(300):
            key = pick.randrange(5)
            with locks.hold(key):
                inside[key] += 1
                assert inside[key] == 1
                most = max(most, len(locks))
                inside[key] -= 1

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(job, range(8)))
    assert len(locks) == 0
    assert most <= 5


def test_an_unrelated_key_is_free_while_one_is_held():
    locks = KeyedLock()
    with locks.hold("a"), locks.hold("b", timeout=0):
        assert len(locks) == 2
        assert not locks.acquire("a", timeout=0)
    assert len(locks) == 0


def test_threads_are_served_in_the_order_they_asked():
    locks, order, threads = KeyedLock(), [], []

    def job(number):
        with locks.hold("key"):
            order.append(number)

    with locks.hold("key"):
        for number in range(10):
            threads.append(threading.Thread(target=job, args=(number,), daemon=True))
            threads[-1].start()
            until_waiting(locks, "key", number + 1)
    for thread in threads:
        thread.join(LIMIT)
        assert not thread.is_alive()
    assert order == list(range(10))
    assert len(locks) == 0


def test_a_thread_that_gives_up_leaves_the_line():
    locks = KeyedLock()
    with locks.hold("key"):
        with pytest.raises(TimeoutError, match="'key'"), locks.hold("key", timeout=0.01):
            raise AssertionError("not reached")
        assert waiting(locks, "key") == 0
    with locks.hold("key", timeout=0):
        assert len(locks) == 1


class LateLock:
    """Stands for the lock a caller sleeps on: gives up, perhaps just after it was handed over."""

    def __init__(self, locks, handed, interrupted):
        self.locks, self.handed, self.interrupted = locks, handed, interrupted

    def acquire(self, timeout=None):
        if timeout is None:
            return True
        if self.handed:
            self.locks.release("key")
        if self.interrupted:
            raise KeyboardInterrupt
        return False

    def release(self):
        self.released = True


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("handed", [False, True])
def test_a_lock_handed_over_at_the_last_moment_is_not_lost(monkeypatch, handed, interrupted):
    locks = KeyedLock()
    locks.acquire("key")
    monkeypatch.setattr(
        "velopt.concurrency.keyed_lock.optimized.Lock",
        lambda: LateLock(locks, handed, interrupted),
    )
    if interrupted:
        with pytest.raises(KeyboardInterrupt):
            locks.acquire("key", timeout=1)
        assert len(locks) == (0 if handed else 1)  # passed on, or still with its first holder
    else:
        assert locks.acquire("key", timeout=1) == handed
        assert waiting(locks, "key") == 0


def test_wrong_use_is_refused():
    locks = KeyedLock()
    with pytest.raises(RuntimeError, match="not held"):
        locks.release("key")
    with pytest.raises(ValueError, match="negative"):
        locks.acquire("key", timeout=-1)
    with pytest.raises(RuntimeError, match="not held"):
        AsyncKeyedLock().release("key")


@pytest.mark.parametrize("make", [KeyedLock, AsyncKeyedLock])
def test_an_error_inside_gives_the_lock_back(make):
    locks = make()

    async def main():
        with pytest.raises(LookupError):
            if make is KeyedLock:
                with locks.hold(None):
                    raise LookupError
            async with locks.hold(None):
                raise LookupError

    run(main())
    assert len(locks) == 0


# Tasks


def test_tasks_exclude_each_other_by_key_in_order():
    async def main():
        locks, order, inside = AsyncKeyedLock(), {}, dict.fromkeys(range(4), 0)

        async def job(number, key):
            async with locks.hold(key):
                inside[key] += 1
                assert inside[key] == 1
                order.setdefault(key, []).append(number)
                await turns(number % 3)
                inside[key] -= 1

        pick = random.Random(2)
        await asyncio.gather(*(job(number, pick.randrange(4)) for number in range(400)))
        assert sum(map(len, order.values())) == 400
        assert all(numbers == sorted(numbers) for numbers in order.values())
        assert len(locks) == 0

    run(main())


def test_unrelated_keys_run_side_by_side():
    async def main():
        locks, together = AsyncKeyedLock(), asyncio.Barrier(20)

        async def job(key):
            async with locks.hold(key):
                assert len(locks) <= 20
                await together.wait()

        await asyncio.gather(*(job(key) for key in range(20)))
        assert len(locks) == 0

    run(main())


@pytest.mark.parametrize("first", ["cancel", "release"])
def test_a_cancelled_wait_never_loses_the_lock(first):
    async def main():
        locks = AsyncKeyedLock()
        await locks.acquire("key")
        leaver = asyncio.create_task(locks.acquire("key"))
        stayer = asyncio.create_task(locks.acquire("key"))
        await turns(1)
        # Both happen in one turn of the loop, before the leaver can react.
        if first == "cancel":
            leaver.cancel()
            locks.release("key")
        else:
            locks.release("key")
            leaver.cancel()
        with pytest.raises(asyncio.CancelledError):
            await leaver
        await stayer
        assert waiting(locks, "key") == 0
        third = asyncio.create_task(locks.acquire("key"))
        await turns(3)
        assert not third.done(), "two tasks hold the same key"
        locks.release("key")
        await third
        locks.release("key")
        assert len(locks) == 0

    run(main())


def test_random_cancellations_lose_nothing_and_let_nobody_in_twice():
    async def main():
        locks, pick, inside, done = AsyncKeyedLock(), random.Random(3), [0, 0, 0], 0

        async def job(key):
            nonlocal done
            async with locks.hold(key):
                inside[key] += 1
                assert inside[key] == 1
                try:
                    await turns(pick.randrange(3))
                finally:
                    inside[key] -= 1
            done += 1

        jobs = [asyncio.create_task(job(pick.randrange(3))) for _ in range(600)]
        for task in pick.sample(jobs, 300):
            await turns(pick.randrange(2))
            task.cancel()
        results = await asyncio.gather(*jobs, return_exceptions=True)
        assert {type(result) for result in results} <= {type(None), asyncio.CancelledError}
        assert done == results.count(None) >= 300
        assert len(locks) == 0

    run(main())


def test_a_timeout_around_the_wait_works():
    async def main():
        locks = AsyncKeyedLock()
        async with locks.hold("key"):
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.01), locks.hold("key"):
                    raise AssertionError("not reached")
        assert len(locks) == 0

    run(main())
