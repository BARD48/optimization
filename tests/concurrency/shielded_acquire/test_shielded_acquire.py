import asyncio

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.shielded_acquire import acquire_safely, baseline


def run(main):
    return run_virtual(main, strict=True)


class Pool:
    """Grants in the middle of ``acquire`` and frees in the middle of ``release``."""

    def __init__(self, steps=2):
        self.steps, self.held, self.granted, self.freed = steps, set(), 0, 0

    async def acquire(self):
        for _ in range(self.steps):
            await asyncio.sleep(0)
        self.granted += 1
        self.held.add(self.granted)
        token = self.granted
        for _ in range(self.steps):
            await asyncio.sleep(0)
        return token

    async def release(self, token):
        for _ in range(self.steps):
            await asyncio.sleep(0)
        self.held.remove(token)
        self.freed += 1
        for _ in range(self.steps):
            await asyncio.sleep(0)


async def cancelled_at(manager, first, second=None):
    """Run one worker, cancel it after ``first`` turns of the loop and again ``second`` later."""
    pool, body = Pool(), []

    async def work():
        async with manager(pool.acquire, pool.release) as token:
            body.append("in")
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            body.append("out")
        return token

    task = asyncio.create_task(work())
    for wait in (first, second):
        if wait is not None:
            for _ in range(wait):
                await asyncio.sleep(0)
            task.cancel()
    await asyncio.wait({task})
    return pool, body, task


@pytest.mark.parametrize("second", [None, 0, 1, 2, 3, 5, 8])
def test_no_leak_whatever_the_step_of_the_cancellation(second):
    async def main():
        endings = set()
        for first in range(30):
            pool, body, task = await cancelled_at(acquire_safely, first, second)
            assert not pool.held and pool.granted == pool.freed
            endings.add((tuple(body), task.cancelled()))
        return endings

    # cancelled before the body, inside it, during the release, and not at all
    assert run(main()) == {
        ((), True),
        (("in",), True),
        (("in", "out"), True),
        (("in", "out"), False),
    }


def test_the_same_steps_do_leak_with_a_plain_await():
    async def main():
        return [bool((await cancelled_at(baseline.acquire_safely, k))[0].held) for k in range(30)]

    leaks = run(main())
    assert any(leaks) and not all(leaks)


def test_the_result_and_the_order_without_any_cancellation():
    async def main():
        results = []
        for manager in (baseline.acquire_safely, acquire_safely):
            pool = Pool()
            async with manager(pool.acquire, pool.release) as token:
                assert pool.held == {token}
            assert not pool.held
            results.append(token)
        assert results[0] == results[1]

    run(main())


def test_an_error_in_the_body_still_releases():
    async def main():
        pool = Pool()
        with pytest.raises(LookupError):
            async with acquire_safely(pool.acquire, pool.release):
                raise LookupError
        assert not pool.held and pool.freed == 1

    run(main())


def test_an_error_of_acquire_is_raised_and_nothing_is_released():
    async def main():
        pool = Pool()

        async def refuse():
            await asyncio.sleep(1)
            raise ConnectionError("no")

        with pytest.raises(ConnectionError):
            async with acquire_safely(refuse, pool.release):
                raise AssertionError("the body must not run")

        async def work():
            async with acquire_safely(refuse, pool.release):
                raise AssertionError("the body must not run")

        task = asyncio.create_task(work())
        await asyncio.sleep(0.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert pool.freed == 0

    run(main())


def test_an_error_of_release_is_not_hidden():
    async def main():
        async def acquire():
            return "lease"

        async def broken(_):
            await asyncio.sleep(1)
            raise OSError("cannot give it back")

        with pytest.raises(OSError, match="give it back"):
            async with acquire_safely(acquire, broken):
                await asyncio.sleep(0)

        async def work():
            async with acquire_safely(acquire, broken):
                await asyncio.sleep(0)

        task = asyncio.create_task(work())
        await asyncio.sleep(0.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError) as caught:
            await task
        assert isinstance(caught.value.__cause__, OSError)

    run(main())


def test_a_timeout_around_it_becomes_a_timeout_error():
    async def main():
        given_back = []

        async def slow():
            await asyncio.sleep(5)
            return "lease"

        async def release(lease):
            given_back.append(lease)

        with pytest.raises(TimeoutError):
            async with asyncio.timeout(1), acquire_safely(slow, release):
                raise AssertionError("the body must not run")
        assert given_back == ["lease"]

    run(main())
