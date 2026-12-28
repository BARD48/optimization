import asyncio
import random

import pytest

from velopt.concurrency.fan_out_limit import baseline, gather_limited


def run(main):
    async def guarded():
        result = await asyncio.wait_for(main, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}, "a task was left behind"
        return result

    return asyncio.run(guarded())


async def turns(count):
    for _ in range(count):
        await asyncio.sleep(0)


class Calls:
    """Work that counts its own calls: begun, ended, and open at the same time."""

    def __init__(self, seed=1, broken=None):
        self.pick, self.broken = random.Random(seed), broken
        self.begun = self.ended = self.most = 0

    async def __call__(self, number):
        self.begun += 1
        self.most = max(self.most, self.begun - self.ended)
        try:
            await turns(self.pick.choice([0, 1, 2, 9]))
            if number == self.broken:
                raise LookupError(number)
            return number * 2
        finally:
            self.ended += 1


@pytest.mark.parametrize("limit", [1, 2, 7, 100, 1000])
@pytest.mark.parametrize("count", [0, 1, 2, 150])
def test_same_results_in_the_same_order_within_the_limit(count, limit):
    async def main():
        calls = Calls(limit)
        results = await gather_limited(calls, range(count), limit=limit)
        assert results == await baseline.gather_all(Calls(), range(count))
        assert calls.begun == calls.ended == count
        assert calls.most <= min(limit, count)

    run(main())


def test_all_places_are_used():
    async def main():
        together = asyncio.Barrier(5)
        assert await gather_limited(lambda _: together.wait(), range(5), limit=5)

    run(main())


def test_the_input_is_read_only_when_there_is_a_place():
    async def main():
        calls, read = Calls(), 0

        def items():
            nonlocal read
            for number in range(500):
                read += 1
                assert read - calls.ended <= 3
                yield number

        assert await gather_limited(calls, items(), limit=3) == [n * 2 for n in range(500)]

    run(main())


def test_the_first_failure_is_raised_as_itself_and_nothing_more_starts():
    async def main():
        begun, cleaned, broken = [], [], asyncio.Event()

        async def work(number):
            begun.append(number)
            if number == 2:
                await broken.wait()
                raise LookupError("two")
            if number == 3:
                broken.set()
                await asyncio.sleep(0)  # ends in the same turn in which number 2 fails
                return
            try:
                await asyncio.Event().wait()
            finally:
                await turns(3)
                cleaned.append(number)

        with pytest.raises(LookupError, match="two") as caught:
            await gather_limited(work, range(1000), limit=4)
        assert caught.value.__context__ is None
        assert begun in ([0, 1, 2, 3], [0, 1, 2, 3, 4])
        assert sorted(cleaned) == [n for n in begun if n not in (2, 3)]

    run(main())


def test_a_failure_of_the_input_itself_counts_as_one():
    async def main():
        calls = Calls()

        def items():
            yield from range(10)
            raise OSError("source is gone")

        with pytest.raises(OSError, match="gone"):
            await gather_limited(calls, items(), limit=4)
        assert calls.begun == calls.ended <= 10

    run(main())


@pytest.mark.parametrize("again", [False, True])
def test_cancelling_from_outside_waits_for_all_and_stays_one_cancellation(again):
    async def main():
        begun, cleaned = [], []

        async def work(number):
            begun.append(number)
            try:
                await asyncio.Event().wait()
            finally:
                try:
                    await turns(5)
                finally:
                    cleaned.append(number)

        call = asyncio.create_task(gather_limited(work, range(100), limit=6))
        await turns(3)
        call.cancel()
        if again:
            await turns(2)
            call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
        assert call.cancelled()
        assert sorted(begun) == sorted(cleaned) == list(range(6))

    run(main())


def test_a_timeout_around_it_is_a_plain_timeout():
    async def main():
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.01):
                await gather_limited(lambda _: asyncio.Event().wait(), range(10), limit=2)

    run(main())


def test_many_failures_at_once_leave_no_unseen_error(caplog):
    async def main():
        async def work(number):
            raise ValueError(number)

        with pytest.raises(ValueError, match="0"):
            await gather_limited(work, range(50), limit=10)

    run(main())
    assert not caplog.records


def test_a_limit_below_one_is_refused():
    with pytest.raises(ValueError, match="at least 1"):
        run(gather_limited(Calls(), [1], limit=0))
