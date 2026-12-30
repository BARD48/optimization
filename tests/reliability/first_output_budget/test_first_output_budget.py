import asyncio
import random
from contextlib import aclosing

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.reliability.first_output_budget import OutputCut, first_within


def run(main):
    return run_virtual(main, strict=True)


class Producer:
    """Preparations are negative numbers, output is 1, 2, 3... One item a second."""

    def __init__(self, preparations, outputs=3, *, seconds=1.0, again=None):
        self.plan = {True: (preparations, outputs), False: again or (0, outputs)}
        self.seconds = seconds
        self.opened, self.closed, self.produced = [], 0, 0

    async def __call__(self, optional_phase):
        self.opened.append(optional_phase)
        preparations, outputs = self.plan[optional_phase]
        try:
            for number in (*range(-preparations, 0), *range(1, outputs + 1)):
                await asyncio.sleep(self.seconds)
                self.produced += 1
                yield number
        finally:
            self.closed += 1


async def read(producer, **budgets):
    """What was handed out, the second of the first item, the cut, and what was told."""
    loop, told, seen, first = asyncio.get_running_loop(), [], [], None
    began = loop.time()
    items = first_within(
        producer,
        lambda number: number > 0,
        **{"first_seconds": 5, "total_seconds": 20, **budgets},
        on_retry=told.append,
        clock=loop.time,
    )
    cut = None
    async with aclosing(items):
        try:
            async for item in items:
                first = first or round(loop.time() - began)
                seen.append(item)
        except OutputCut as error:
            cut = error
    assert producer.closed == len(producer.opened)
    return seen, first, cut, told


def test_a_short_preparation_is_left_alone():
    producer = Producer(3)
    assert run(read(producer)) == ([1, 2, 3], 4, None, [])
    assert producer.opened == [True]


def test_a_long_one_is_cut_and_the_stream_opened_once_without_it():
    producer = Producer(1000)
    seen, first, cut, told = run(read(producer))
    assert (seen, first, cut) == ([1, 2, 3], 6, None)
    assert producer.opened == [True, False] and producer.produced <= 5 + 3
    assert [(error.limit, error.started) for error in told] == [("seconds", False)]


def test_after_the_first_output_only_the_total_counts():
    producer = Producer(3, 1000)
    seen, first, cut, told = run(read(producer))
    assert first == 4 and len(seen) in (16, 17) and not told
    assert cut.limit == "seconds" and cut.started and "in the middle" in str(cut)
    assert producer.opened == [True]


def test_the_total_includes_the_first_attempt():
    producer = Producer(1000, 1000)
    seen, first, cut, _ = run(read(producer, total_seconds=10))
    assert first == 6 and len(seen) in (4, 5) and cut.started


def test_a_stream_that_ends_without_output_gets_the_second_chance_too():
    seen, _, cut, told = run(read(Producer(2, 0, again=(0, 2))))
    assert seen == [1, 2] and cut is None and told[0].limit == "end"


@pytest.mark.parametrize("again", [(0, 0), (1000, 1)])
def test_there_is_no_third_attempt(again):
    producer = Producer(1000, again=again)
    seen, _, cut, told = run(read(producer))
    assert seen == [] and len(told) == 1 and producer.opened == [True, False]
    assert not cut.started and "before any" in str(cut)
    assert cut.limit == ("end" if again == (0, 0) else "seconds")


def test_limits_of_size():
    def size(number):
        return abs(number) if number > 0 else 10

    producer = Producer(100, 4)
    seen, first, cut, told = run(read(producer, first_size=25, total_size=1000, size=size))
    assert seen == [1, 2, 3, 4] and first == 4 and cut is None
    assert told[0].limit == "size" and producer.produced == 3 + 4
    producer = Producer(2, 100)  # 20 for the preparation, then 1 + 2 + 3 + ...
    seen, _, cut, told = run(read(producer, first_size=25, total_size=41, size=size))
    assert seen == [1, 2, 3, 4, 5, 6] and not told  # with 7 it would be 48
    assert cut.limit == "size" and cut.started


def test_a_size_is_not_asked_for_without_a_limit():
    def never(item):
        raise AssertionError

    assert run(read(Producer(1), size=never))[0] == [1, 2, 3]


def test_an_injected_clock_counts_time_that_the_loop_does_not_see():
    async def main():
        now, opened = 0.0, []

        async def busy(optional_phase):
            nonlocal now
            opened.append(optional_phase)
            for number in (*range(-100 if optional_phase else 0, 0), 1, 2):
                now += 1  # computes without ever giving the loop a turn
                yield number

        items = first_within(
            busy, lambda n: n > 0, first_seconds=5, total_seconds=20, clock=lambda: now
        )
        assert [item async for item in items] == [1, 2]
        assert opened == [True, False] and now == 5 + 2

    asyncio.run(main())


def test_errors_are_raised_and_not_repeated():
    async def main():
        for error in (OSError("gone"), TimeoutError("of the producer")):
            opened = []

            async def broken(optional_phase, opened=opened, error=error):
                opened.append(optional_phase)
                yield -1
                raise error

            items = first_within(broken, lambda n: n > 0, first_seconds=5, total_seconds=9)
            with pytest.raises(type(error), match=str(error)):
                await anext(items)
            assert opened == [True]

    run(main())


@pytest.mark.parametrize("moment", ["before the output", "during the output"])
def test_a_consumer_that_leaves_closes_the_stream(moment):
    async def main():
        producer = Producer(3, 100)

        async def consume():
            await read(producer, total_seconds=50)

        task = asyncio.create_task(consume())
        await asyncio.sleep(1.5 if moment == "before the output" else 8)
        task.cancel()
        await asyncio.wait([task])
        assert task.cancelled() and producer.closed == 1 and producer.opened == [True]

    run(main())


def test_streams_without_aclose_and_streams_that_fail_to_close():
    class Plain:
        def __init__(self, items):
            self.items = iter(items)

        def __aiter__(self):
            return self

        async def __anext__(self):
            for item in self.items:
                return item
            raise StopAsyncIteration

    class Grumpy(Plain):
        async def aclose(self):
            raise OSError("cannot close")

    async def main():
        for kind in (Plain, Grumpy):
            items = first_within(
                lambda phase, kind=kind: kind([-1] if phase else [None, 5]),
                lambda item: item is None or item > 0,
                first_seconds=1,
                total_seconds=2,
            )
            assert [item async for item in items] == [None, 5]

    run(main())


def test_random_streams_keep_the_budgets():
    async def main():
        pick, loop = random.Random(6), asyncio.get_running_loop()
        for _ in range(100):
            preparations, outputs = pick.randrange(12), pick.randrange(12)
            producer, began = Producer(preparations, outputs), loop.time()
            seen, _, cut, told = await read(producer, first_seconds=6.5, total_seconds=12.5)
            fits = outputs and preparations + 1 <= 6
            assert bool(told) == (not fits)
            assert seen == list(range(1, len(seen) + 1))
            assert loop.time() - began <= 12.6
            assert (cut is None) == (0 < outputs == len(seen))

    run(main())


@pytest.mark.parametrize(
    "wrong",
    [
        {"first_seconds": 0},
        {"first_seconds": 30},
        {"first_size": 0},
        {"first_size": 5, "total_size": 4},
    ],
)
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError, match="budgets"):
        run(read(Producer(1), **wrong))
