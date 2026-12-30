import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.prefetch_one import baseline, prefetch


def run(main):
    return run_virtual(main, strict=True)


class Source:
    """Makes ``count`` numbers, one second each, and notes what it did."""

    def __init__(self, count, seconds=1.0, fail_at=None):
        self.count, self.seconds, self.fail_at = count, seconds, fail_at
        self.begun = self.made = self.running = 0
        self.closed = False

    async def items(self):
        try:
            for number in range(self.count):
                self.begun += 1
                self.running += 1
                assert self.running == 1
                try:
                    await asyncio.sleep(self.seconds)
                finally:
                    self.running -= 1
                if number == self.fail_at:
                    raise LookupError(number)
                self.made += 1
                yield number
        finally:
            await asyncio.sleep(0.1)
            self.closed = True


@pytest.mark.parametrize("count", [0, 1, 2, 25])
def test_the_items_and_their_order(count):
    async def main():
        results = []
        for way in (baseline.one_by_one, baseline.all_ahead, prefetch):
            source = Source(count)
            async with way(source.items()) as items:
                results.append([item async for item in items])
            assert source.closed
        assert results == [list(range(count))] * 3 and items.discarded == 0

    run(main())


def test_one_is_prepared_while_one_is_used_and_never_more():
    async def main():
        pick, source, used = random.Random(1), Source(40), 0
        now = asyncio.get_running_loop().time
        async with prefetch(source.items()) as items:
            async for _ in items:
                assert source.made - used == 1
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                assert source.begun == min(40, used + 2)
                await asyncio.sleep(pick.choice((0, 0.5, 3, 10)))
                used += 1
                assert source.made - used <= 1

        started = now()
        async with prefetch(Source(10).items()) as items:
            async for _ in items:
                await asyncio.sleep(1)
        assert now() - started == pytest.approx(11)  # and not 20

    run(main())


@pytest.mark.parametrize(("pause", "made"), [(0.5, 3), (5, 4)])
def test_stopping_early_cancels_or_discards_the_one_ahead(pause, made):
    async def main():
        source = Source(100)
        async with prefetch(source.items()) as items:
            async for number in items:
                if number == 2:
                    await asyncio.sleep(pause)
                    break
        assert items.discarded == 1 and source.begun == 4 and source.made == made
        assert source.closed
        with pytest.raises(StopAsyncIteration):
            await anext(items)

    run(main())


def test_an_error_of_the_source_comes_in_its_place():
    async def main():
        seen, source = [], Source(9, fail_at=3)
        with pytest.raises(LookupError):
            async with prefetch(source.items()) as items:
                async for number in items:
                    seen.append(number)
        assert seen == [0, 1, 2] and items.discarded == 0

        async with prefetch(Source(9, fail_at=3).items()) as items:
            for _ in range(3):
                await anext(items)
            await asyncio.sleep(5)  # the error is there, but nobody asks for it
        assert items.discarded == 0

    run(main())


def test_an_error_in_the_loop_ends_the_source():
    async def main():
        source = Source(9)
        with pytest.raises(ZeroDivisionError):
            async with prefetch(source.items()) as items:
                async for number in items:
                    assert 1 / number
        assert source.closed and items.discarded == 1

    run(main())


def test_a_timeout_while_waiting_loses_no_item():
    async def main():
        seen = []
        async with prefetch(Source(5, seconds=3).items()) as items:
            while True:
                try:
                    async with asyncio.timeout(1):
                        seen.append(await anext(items))
                except TimeoutError:
                    continue
                except StopAsyncIteration:
                    break
        assert seen == [0, 1, 2, 3, 4]

    run(main())


@pytest.mark.parametrize("times", [1, 2, 3])
def test_a_cancelled_consumer_leaves_nothing_running(times):
    async def main():
        source = Source(9, seconds=100)

        async def consume():
            async with prefetch(source.items()) as items:
                async for _ in items:
                    raise AssertionError("no item can be there yet")

        task = asyncio.create_task(consume())
        for _ in range(times):
            await asyncio.sleep(0.03)
            task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert source.closed and source.running == 0

    run(main())


def test_two_consumers_share_the_items():
    async def main():
        async with prefetch(Source(20).items()) as items:

            async def consume():
                got = []
                async for item in items:
                    got.append(item)
                    await asyncio.sleep(1.5)
                return got

            first, second = await asyncio.gather(consume(), consume())
        assert sorted(first + second) == list(range(20)) and first and second

    run(main())


def test_other_iterators_and_use_outside_of_the_block():
    async def main():
        class Plain:
            def __init__(self):
                self.left = 3

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self.left:
                    raise StopAsyncIteration
                self.left -= 1
                return self.left

        async with prefetch(Plain()) as items:
            assert [item async for item in items] == [2, 1, 0]
        with pytest.raises(RuntimeError, match="async with"):
            await anext(prefetch(Plain()))

    run(main())
