import asyncio
import random

import pytest

from velopt.concurrency.bounded_pipeline import baseline, run_pipeline

LIMIT = 5


def run(main):
    async def guarded():
        result = await asyncio.wait_for(main, LIMIT)
        assert asyncio.all_tasks() == {asyncio.current_task()}, "a task was left behind"
        return result

    return asyncio.run(guarded())


async def turns(count):
    for _ in range(count):
        await asyncio.sleep(0)


class Source:
    """An async generator that remembers how far it was read and whether it was closed."""

    def __init__(self, count, pause=0):
        self.count, self.pause, self.read, self.closed = count, pause, 0, False

    async def __call__(self):
        try:
            for number in range(self.count):
                self.read += 1
                yield number
                await turns(self.pause)
        finally:
            await asyncio.sleep(0)
            self.closed = True


def uneven(seed):
    waits = random.Random(seed).choices([0, 1, 2, 15], k=1000)

    async def work(number):
        await turns(waits[number])
        return number * number

    return work


@pytest.mark.parametrize("ordered", [True, False])
@pytest.mark.parametrize(("workers", "max_queued"), [(1, 1), (3, 2), (8, 1), (2, 50)])
def test_same_results_as_the_endless_queue_within_the_limits(workers, max_queued, ordered):
    async def main():
        expected, results = [], []
        await baseline.run_pipeline(Source(200)(), uneven(1), expected.append, workers=workers)
        source = Source(200)
        stats = await run_pipeline(
            source(),
            uneven(1),
            results.append,
            workers=workers,
            max_queued=max_queued,
            ordered=ordered,
        )
        assert (results if ordered else sorted(results)) == expected
        assert source.closed
        assert stats.items == 200
        assert stats.peak_queued <= max_queued
        assert stats.peak_open <= workers + max_queued

    run(main())


def test_one_slow_item_does_not_let_finished_ones_pile_up():
    async def main():
        release, results, source = asyncio.Event(), [], Source(1000)

        async def work(number):
            if number == 0:
                await release.wait()
            return number

        running = asyncio.create_task(
            run_pipeline(source(), work, results.append, workers=3, max_queued=4)
        )
        await turns(200)
        assert results == [] and source.read == 3 + 4
        release.set()
        await running
        assert results == list(range(1000))

    run(main())


def test_without_an_order_a_slow_item_holds_nobody_back():
    async def main():
        release, results = asyncio.Event(), []

        async def work(number):
            if number == 0:
                await release.wait()
            return number

        def deliver(number):
            results.append(number)
            if len(results) == 49:
                release.set()

        await run_pipeline(range(50), work, deliver, workers=2, ordered=False)
        assert results[-1] == 0 and sorted(results) == list(range(50))

    run(main())


def test_a_slow_consumer_slows_the_source():
    async def main():
        source, delivered = Source(300), 0

        async def deliver(number):
            nonlocal delivered
            await turns(3)
            assert number == delivered, "delivered twice at once or out of order"
            delivered += 1
            assert source.read - delivered <= 2 + 3

        await run_pipeline(
            source(), uneven(2), lambda n: deliver(int(n**0.5)), workers=2, max_queued=3
        )
        assert delivered == 300

    run(main())


@pytest.mark.parametrize("items", [[], [5], range(3), (n for n in range(3)), Source(0)()])
def test_plain_empty_and_short_sources(items):
    async def main():
        results = []
        stats = await run_pipeline(items, uneven(3), results.append)
        assert stats.items == len(results) <= 3

    run(main())


@pytest.mark.parametrize("part", ["source", "work", "deliver"])
def test_the_first_failure_stops_the_rest_and_is_raised_as_itself(part):
    async def main():
        begun, ended, closed = 0, 0, False

        async def source():
            nonlocal closed
            try:
                for number in range(10_000):
                    if part == "source" and number == 40:
                        raise KeyError("source")
                    yield number
            finally:
                closed = True

        async def work(number):
            nonlocal begun, ended
            begun += 1
            try:
                await turns(3)
                if part == "work" and number == 40:
                    raise KeyError("work")
            finally:
                await asyncio.sleep(0)
                ended += 1
            return number

        async def deliver(number):
            if part == "deliver" and number == 40:
                raise KeyError("deliver")

        with pytest.raises(KeyError, match=part):
            await run_pipeline(source(), work, deliver, workers=4, max_queued=4)
        assert closed
        assert begun == ended < 60

    run(main())


def test_a_failing_plain_generator_is_closed_too():
    async def main():
        closed = []

        def source():
            try:
                yield from range(100)
            finally:
                closed.append(True)

        async def work(number):
            raise ValueError(number)

        with pytest.raises(ValueError, match="0"):
            await run_pipeline(source(), work, print)
        assert closed == [True]

    run(main())


@pytest.mark.parametrize("again", [False, True])
def test_cancelling_ends_all_parts_even_when_done_twice(again):
    async def main():
        source, cleaned, begun = Source(1000), 0, asyncio.Event()

        async def work(number):
            nonlocal cleaned
            begun.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned += 1
                await turns(5)

        running = asyncio.create_task(run_pipeline(source(), work, print, workers=3))
        await begun.wait()
        await turns(5)
        running.cancel()
        if again:
            await turns(2)
            running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert running.cancelled()
        assert cleaned == 3
        assert source.closed

    run(main())


def test_work_that_is_cancelled_from_within_does_not_lose_an_item_silently():
    async def main():
        async def work(number):
            raise asyncio.CancelledError

        with pytest.raises(asyncio.CancelledError):
            await run_pipeline(range(10), work, print)

    run(main())


@pytest.mark.parametrize("options", [{"workers": 0}, {"max_queued": 0}])
def test_wrong_limits_are_refused(options):
    with pytest.raises(ValueError, match="at least 1"):
        run(run_pipeline([], uneven(0), print, **options))
