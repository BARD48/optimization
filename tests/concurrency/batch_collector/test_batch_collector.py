import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.batch_collector import BatchCollector, baseline


def run(main):
    return run_virtual(main, strict=True)


class Store:
    """Squares numbers, fails for negative ones, and notes each call and its moment."""

    def __init__(self, seconds=0.0):
        self.seconds, self.calls = seconds, []
        self.started = asyncio.get_running_loop().time()

    async def __call__(self, items):
        self.calls.append((round(asyncio.get_running_loop().time() - self.started, 3), items))
        await asyncio.sleep(self.seconds)
        return [KeyError(item) if item < 0 else item * item for item in items]


def test_what_arrives_within_the_window_goes_together():
    async def main():
        store = Store()

        async def later(collector, delay, item):
            await asyncio.sleep(delay)
            return await collector.get(item)

        async with BatchCollector(store, window=10) as collector:
            results = await asyncio.gather(
                *(later(collector, at, item) for at, item in ((0, 1), (4, 2), (9, 3), (12, 4)))
            )
        assert results == [1, 4, 9, 16]
        assert store.calls == [(10, [1, 2, 3]), (22, [4])]

    run(main())


def test_a_full_batch_does_not_wait():
    async def main():
        store = Store()
        async with BatchCollector(store, max_items=3, window=10) as collector:
            results = await asyncio.gather(*(collector.get(item) for item in range(8)))
        assert results == [item * item for item in range(8)]
        assert store.calls == [(0, [0, 1, 2]), (0, [3, 4, 5]), (10, [6, 7])]

    run(main())


def test_an_item_that_fails_harms_only_its_caller():
    async def main():
        async with BatchCollector(Store()) as collector:
            results = await asyncio.gather(
                *(collector.get(item) for item in (2, -1, 3, 2)), return_exceptions=True
            )
        assert [results[0], results[2], results[3]] == [4, 9, 4]
        assert isinstance(results[1], KeyError)

    run(main())


@pytest.mark.parametrize("kind", ["raises", "too few", "too many", "cancels itself"])
def test_a_failed_batch_reaches_all_of_its_callers_and_no_others(kind):
    async def main():
        async def call(items):
            await asyncio.sleep(1)
            if 1 not in items:
                return items
            if kind == "raises":
                raise ConnectionError("away")
            if kind == "cancels itself":
                raise asyncio.CancelledError
            return items[:-1] if kind == "too few" else [*items, 0]

        expected = {"raises": ConnectionError, "cancels itself": RuntimeError}.get(kind, ValueError)
        async with BatchCollector(call, max_items=3) as collector:
            results = await asyncio.gather(
                *(collector.get(item) for item in range(6)), return_exceptions=True
            )
        assert [type(result) for result in results[:3]] == [expected] * 3
        assert results[3:] == [3, 4, 5]

    run(main())


def test_a_cancelled_caller_does_not_disturb_the_others():
    async def main():
        store = Store(seconds=5)
        async with BatchCollector(store, window=10) as collector:
            callers = [asyncio.create_task(collector.get(item)) for item in range(4)]
            await asyncio.sleep(1)
            callers[1].cancel()  # before the batch is sent: its item stays out
            await asyncio.sleep(12)
            callers[2].cancel()  # while the call runs
            results = await asyncio.gather(*callers, return_exceptions=True)
        assert store.calls == [(10, [0, 2, 3])]
        assert [results[0], results[3]] == [0, 9]
        assert callers[1].cancelled() and callers[2].cancelled()

    run(main())


def test_nothing_is_sent_when_every_caller_has_gone():
    async def main():
        store = Store()
        async with BatchCollector(store, window=10) as collector:
            callers = [asyncio.create_task(collector.get(item)) for item in range(3)]
            await asyncio.sleep(1)
            for caller in callers:
                caller.cancel()
            await asyncio.sleep(20)
            assert store.calls == []
            assert await collector.get(5) == 25

    run(main())


def test_closing_sends_what_waits_and_refuses_more():
    async def main():
        store = Store(seconds=3)
        collector = BatchCollector(store, window=100)
        callers = [asyncio.create_task(collector.get(item)) for item in range(3)]
        await asyncio.sleep(1)
        await collector.aclose()
        assert await asyncio.gather(*callers) == [0, 1, 4]
        assert store.calls == [(1, [0, 1, 2])]
        with pytest.raises(RuntimeError, match="closed"):
            await collector.get(1)
        await collector.aclose()

    run(main())


@pytest.mark.parametrize("times", [1, 2])
def test_a_cancelled_close_leaves_neither_calls_nor_waiting_callers(times):
    async def main():
        cleaned = []

        async def call(items):
            try:
                await asyncio.sleep(1000)
            finally:
                await asyncio.sleep(1)
                cleaned.extend(items)

        collector = BatchCollector(call, max_items=2)
        callers = [asyncio.create_task(collector.get(item)) for item in range(4)]
        await asyncio.sleep(1)
        closing = asyncio.create_task(collector.aclose())
        for _ in range(times):
            await asyncio.sleep(0.3)
            closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert [str(result) for result in results] == ["the batch was cancelled"] * 4
        assert sorted(cleaned) == [0, 1, 2, 3]

    run(main())


@pytest.mark.parametrize("seed", range(4))
def test_random_traffic_gives_each_caller_its_own_result(seed):
    async def main():
        pick = random.Random(seed)
        items = [pick.randrange(-20, 100) for _ in range(300)]
        delays = [pick.random() * 5 for _ in items]
        both = []
        for make in (baseline.CallEach, lambda call: BatchCollector(call, max_items=7, window=0.1)):
            store = Store(seconds=0.3)

            async def ask(collector, item, delay):
                await asyncio.sleep(delay)
                try:
                    return await collector.get(item)
                except KeyError as error:
                    return error.args

            async with make(store) as collector:
                both.append(
                    await asyncio.gather(
                        *(ask(collector, i, d) for i, d in zip(items, delays, strict=True))
                    )
                )
            assert all(len(batch) <= 7 for _, batch in store.calls)
        assert both[0] == both[1] and len(store.calls) < 100

    run(main())


def test_wrong_arguments():
    for wrong in ({"max_items": 0}, {"window": -1}):
        with pytest.raises(ValueError, match="max_items"):
            BatchCollector(print, **wrong)
