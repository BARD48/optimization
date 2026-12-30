import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.byte_bounded_queue import ByteQueue, baseline


def run(main):
    return run_virtual(main, strict=True)


def make(max_items, max_bytes):
    return ByteQueue(max_items=max_items, max_bytes=max_bytes, size=lambda item: item[1])


@pytest.mark.parametrize("seed", range(6))
def test_random_traffic_keeps_both_limits_and_the_order(seed):
    async def main():
        pick, queue, taken = random.Random(seed), make(5, 100), []
        sizes = [pick.choice((0, 1, 10, 40, 100, 250)) for _ in range(200)]

        async def produce():
            for number, size in enumerate(sizes):
                await queue.put((number, size))
                assert len(queue) <= 5
                assert queue.held_bytes <= 100 or len(queue) == 1
                await asyncio.sleep(pick.choice((0, 0, 1)))

        async def consume():
            for _ in sizes:
                taken.append(await queue.get())
                await asyncio.sleep(pick.choice((0, 0, 1, 2)))

        await asyncio.gather(produce(), consume())
        assert taken == list(enumerate(sizes))
        assert len(queue) == queue.held_bytes == 0

    run(main())


def test_an_item_above_the_limit_passes_alone_and_nothing_overtakes_it():
    async def main():
        queue, entered = make(10, 100), []

        async def put(name, size):
            await queue.put((name, size))
            entered.append(name)

        tasks = [
            asyncio.create_task(put(name, size))
            for name, size in (("a", 60), ("b", 30), ("huge", 500), ("c", 1), ("d", 1))
        ]
        await asyncio.sleep(1)
        assert entered == ["a", "b"]  # "c" would fit but "huge" came first
        await queue.get()
        await asyncio.sleep(1)
        assert entered == ["a", "b"]
        await queue.get()
        await asyncio.sleep(1)
        assert entered == ["a", "b", "huge"] and queue.held_bytes == 500
        assert (await queue.get())[0] == "huge"
        await asyncio.gather(*tasks)
        assert entered == ["a", "b", "huge", "c", "d"]

    run(main())


def test_the_number_of_items_is_a_limit_of_its_own():
    async def main():
        queue = make(2, 100)
        await queue.put(("a", 0))
        await queue.put(("b", 0))
        third = asyncio.create_task(queue.put(("c", 0)))
        await asyncio.sleep(1)
        assert not third.done() and len(queue) == 2
        await queue.get()
        await third

    run(main())


def test_a_newcomer_does_not_slip_in_before_those_who_were_let_in():
    async def main():
        queue = make(1, 100)
        await queue.put((0, 1))
        waiting = asyncio.create_task(queue.put((1, 1)))
        await asyncio.sleep(1)
        assert (await queue.get())[0] == 0  # "1" may enter now, but its task has not run yet
        late = asyncio.create_task(queue.put((2, 1)))
        assert [(await queue.get())[0] for _ in range(2)] == [1, 2]
        await asyncio.gather(waiting, late)

    run(main())


@pytest.mark.parametrize("seed", range(6))
def test_cancelled_producers_and_consumers_lose_and_double_nothing(seed):
    async def main():
        pick, queue = random.Random(seed), make(3, 100)
        put, taken = [], []

        async def produce(number):
            await asyncio.sleep(pick.random() * 20)
            item = (number, pick.choice((5, 60, 150)))
            await queue.put(item)
            put.append(item)

        async def consume():
            await asyncio.sleep(pick.random() * 20)
            taken.append(await queue.get())

        tasks = [asyncio.create_task(produce(number)) for number in range(80)]
        tasks += [asyncio.create_task(consume()) for _ in range(60)]
        for _ in range(60):
            await asyncio.sleep(pick.choice((0, 0, 0.4)))
            pick.choice(tasks).cancel()
        await asyncio.sleep(30)
        while len(queue):
            taken.append(await queue.get())
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        assert sorted(taken) == sorted(put)
        assert queue._count == queue._bytes == queue._arriving == 0

    run(main())


def test_room_that_comes_together_with_a_cancellation_goes_to_the_next():
    async def main():
        queue = make(1, 100)
        await queue.put(("first", 1))
        cancelled = asyncio.create_task(queue.put(("cancelled", 1)))
        next_one = asyncio.create_task(queue.put(("next", 1)))
        await asyncio.sleep(1)
        await queue.get()
        cancelled.cancel()
        assert (await asyncio.wait_for(queue.get(), 1))[0] == "next"
        await next_one
        assert cancelled.cancelled()

    run(main())


def test_an_item_that_comes_together_with_a_cancellation_goes_to_the_next():
    async def main():
        queue = make(5, 100)
        first, second = asyncio.create_task(queue.get()), asyncio.create_task(queue.get())
        await asyncio.sleep(1)
        await queue.put(("only", 1))
        first.cancel()
        assert (await asyncio.wait_for(second, 1))[0] == "only"
        with pytest.raises(asyncio.CancelledError):
            await first

    run(main())


def test_the_same_items_as_the_usual_queue():
    async def main():
        results = []
        data = [bytes(size) for size in (3, 0, 700, 12, 90, 90, 90)]
        for queue in (baseline.CountQueue(max_items=2), ByteQueue(max_items=2, max_bytes=100)):

            async def produce(queue=queue):
                for item in data:
                    await queue.put(item)

            producer = asyncio.create_task(produce())
            results.append([await queue.get() for _ in data])
            await producer
        assert results == [data, data]

    run(main())


def test_wrong_arguments():
    for wrong in ({"max_items": 0, "max_bytes": 1}, {"max_items": 1, "max_bytes": 0}):
        with pytest.raises(ValueError, match="at least 1"):
            ByteQueue(**wrong)

    async def main():
        with pytest.raises(ValueError, match="negative"):
            await make(1, 1).put(("a", -1))

    run(main())
