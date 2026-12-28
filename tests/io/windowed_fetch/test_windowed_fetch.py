import asyncio
import gc
import itertools
import random
import weakref
from contextlib import aclosing

import pytest

from velopt.io.windowed_fetch import Item, fetch_ordered
from velopt.io.windowed_fetch.baseline import fetch_one_by_one


def run(coroutine):
    async def guarded():
        result = await asyncio.wait_for(coroutine, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}
        return result

    return asyncio.run(guarded())


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


class Store:
    """Reads wait until the test answers them."""

    def __init__(self):
        self.open, self.started, self.cancelled = {}, [], []

    async def fetch(self, key):
        self.started.append(key)
        self.open[key] = asyncio.get_running_loop().create_future()
        try:
            return await self.open[key]
        except asyncio.CancelledError:
            self.cancelled.append(key)
            raise
        finally:
            del self.open[key]

    def answer(self, key, value=None):
        if isinstance(value, Exception):
            self.open[key].set_exception(value)
        else:
            self.open[key].set_result(value or f"value {key}")


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_items_keep_their_order_however_the_reads_end(order):
    async def main():
        store, seen = Store(), []

        async def consume():
            async for item in fetch_ordered(range(3), store.fetch, window=3):
                seen.append(item.key)

        task = asyncio.ensure_future(consume())
        await settle()
        answered = set()
        for key in order:
            store.answer(key)
            answered.add(key)
            await settle()
            assert seen == list(itertools.takewhile(answered.__contains__, range(3)))
        await task

    run(main())


@pytest.mark.parametrize("window", [1, 2, 5, 100])
def test_same_as_reading_one_by_one(window):
    async def main():
        pick = random.Random(window)
        keys = [pick.randrange(30) for _ in range(60)] + [3, 0]  # some keys come twice

        async def fetch(key):
            for _ in range(pick.randrange(4)):
                await asyncio.sleep(0)
            if key % 7 == 3:
                raise KeyError(key)
            return key * 10 if key else None

        expected = [item async for item in fetch_one_by_one(keys, fetch)]
        assert [item async for item in fetch_ordered(keys, fetch, window=window)] == expected
        assert Item(3, None, missing=True) in expected and Item(0, None) in expected

    run(main())


def test_the_window_limits_reads_and_objects():
    class Large:
        pass

    async def main():
        alive, running, most_alive, most_running = weakref.WeakSet(), 0, 0, 0

        async def fetch(key):
            nonlocal running, most_running
            running += 1
            most_running = max(most_running, running)
            await asyncio.sleep(0)
            running -= 1
            value = Large()
            alive.add(value)
            return value

        async with aclosing(fetch_ordered(range(12), fetch, window=4)) as items:
            for _ in range(12):
                item = await anext(items)
                await settle()  # a slow consumer: the reads ahead have time to finish
                gc.collect()
                most_alive = max(most_alive, len(alive))
                del item
        assert most_running == 4 and most_alive == 4
        gc.collect()
        assert not alive

    run(main())


def test_keys_are_taken_as_needed():
    async def main():
        taken = []

        def keys():
            for number in itertools.count():
                taken.append(number)
                yield number

        async def fetch(key):
            return key

        async with aclosing(fetch_ordered(keys(), fetch, window=3)) as items:
            assert (await anext(items)).key == 0
            assert taken == [0, 1, 2]
            assert (await anext(items)).key == 1
            assert taken == [0, 1, 2, 3]

    run(main())


def test_an_error_comes_in_its_turn_and_stops_the_rest():
    async def main():
        store, seen = Store(), []

        async def consume():
            async for item in fetch_ordered(range(9), store.fetch, window=3):
                seen.append(item.key)

        task = asyncio.ensure_future(consume())
        await settle()
        store.answer(1, OSError("store is down"))
        await settle()
        assert not task.done() and seen == []
        store.answer(0)
        with pytest.raises(OSError):
            await task
        assert seen == [0]
        assert store.started == [0, 1, 2] and store.cancelled == [2]
        assert not store.open

    run(main())


def test_errors_of_a_plain_function_and_of_the_keys_wait_too():
    async def main():
        async def value():
            return 1

        def fetch(key):
            if key == 1:
                raise OSError("no connection")
            return value()

        items = fetch_ordered([0, 1], fetch)
        assert await anext(items) == Item(0, 1)
        with pytest.raises(OSError):
            await anext(items)

        def broken():
            yield 0
            raise RuntimeError("no more keys")

        store = Store()
        with pytest.raises(RuntimeError):
            await anext(fetch_ordered(broken(), store.fetch))

    run(main())


def test_missing_kinds_can_be_chosen():
    async def main():
        async def fetch(key):
            raise (LookupError if key else FileNotFoundError)(key)

        found = [
            item async for item in fetch_ordered([0, 1], fetch, missing=(OSError, LookupError))
        ]
        assert found == [Item(0, None, True), Item(1, None, True)]
        with pytest.raises(LookupError):
            async for item in fetch_ordered([0, 1], fetch):
                assert item.missing

    run(main())


def test_stopping_early_ends_the_open_reads():
    async def main():
        store = Store()
        async with aclosing(fetch_ordered(range(9), store.fetch, window=3)) as items:
            task = asyncio.ensure_future(anext(items))
            await settle()
            store.answer(0)
            assert (await task).value == "value 0"
        assert sorted(store.cancelled) == [1, 2] and not store.open

    run(main())


def test_cancelling_the_consumer_ends_the_open_reads():
    async def main():
        store = Store()

        async def consume():
            async with aclosing(fetch_ordered(range(9), store.fetch, window=3)) as items:
                async for _ in items:
                    raise AssertionError

        task = asyncio.ensure_future(consume())
        await settle()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sorted(store.cancelled) == [0, 1, 2]

    run(main())


def test_no_keys_and_a_wrong_window():
    async def main():
        store = Store()
        assert [item async for item in fetch_ordered([], store.fetch)] == []
        with pytest.raises(ValueError):
            await anext(fetch_ordered([1], store.fetch, window=0))

    run(main())
