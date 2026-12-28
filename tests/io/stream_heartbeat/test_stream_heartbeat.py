import asyncio
from contextlib import aclosing

import pytest

from velopt.io.stream_heartbeat import with_heartbeat
from velopt.io.stream_heartbeat.baseline import without_heartbeat

HOUR = 3600.0
SOON = 0.001


def run(coroutine):
    async def guarded():
        result = await asyncio.wait_for(coroutine, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}
        return result

    return asyncio.run(guarded())


class Source:
    """An async generator that yields what the test puts in, and tells how it ended."""

    def __init__(self):
        self.queue = asyncio.Queue()
        self.reads = self.cancelled = 0
        self.closed = False

    async def items(self):
        try:
            while True:
                self.reads += 1
                item = await self.queue.get()
                if item is None:
                    return
                if isinstance(item, Exception):
                    raise item
                yield item
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        finally:
            self.closed = True


def test_items_pass_unchanged_and_in_order():
    async def numbers():
        for number in range(100):
            if number % 10 == 0:
                await asyncio.sleep(0)
            yield number

    async def main():
        expected = [item async for item in without_heartbeat(numbers())]
        assert [item async for item in with_heartbeat(numbers(), HOUR, -1)] == expected
        assert [
            item async for item in with_heartbeat(numbers(), SOON, -1) if item != -1
        ] == expected

    run(main())


def test_beats_fill_the_silence_and_the_read_goes_on():
    async def main():
        source = Source()
        async with aclosing(with_heartbeat(source.items(), SOON, "beat")) as stream:
            assert [await anext(stream) for _ in range(3)] == ["beat"] * 3
            source.queue.put_nowait("a")
            assert await until_item(stream) == "a"
            assert [await anext(stream) for _ in range(2)] == ["beat"] * 2
            assert source.reads == 2 and source.cancelled == 0
            source.queue.put_nowait("b")
            source.queue.put_nowait("c")
            assert [await until_item(stream) for _ in range(2)] == ["b", "c"]
            source.queue.put_nowait(None)
            with pytest.raises(StopAsyncIteration):
                await until_item(stream)
        assert source.closed and source.cancelled == 0

    run(main())


async def until_item(stream):
    while (item := await anext(stream)) == "beat":
        continue
    return item


def test_no_beat_while_items_keep_coming():
    async def main():
        source = Source()
        for item in "abc":
            source.queue.put_nowait(item)
        source.queue.put_nowait(None)
        assert [item async for item in with_heartbeat(source.items(), HOUR, "beat")] == list("abc")

    run(main())


def test_an_item_that_equals_the_beat_or_is_none_is_kept():
    async def items():
        yield None
        yield "beat"

    async def main():
        assert [item async for item in with_heartbeat(items(), HOUR, "beat")] == [None, "beat"]
        assert [item async for item in with_heartbeat(empty(), HOUR, "beat")] == []

    async def empty():
        return
        yield

    run(main())


def test_an_item_that_arrives_during_a_beat_is_not_lost():
    async def main():
        source = Source()
        async with aclosing(with_heartbeat(source.items(), SOON, "beat")) as stream:
            assert await anext(stream) == "beat"
            source.queue.put_nowait("a")
            for _ in range(5):
                await asyncio.sleep(0)  # the consumer is slow to come back
            assert await anext(stream) == "a"

    run(main())


def test_nothing_is_read_ahead():
    async def main():
        source = Source()
        for item in "abc":
            source.queue.put_nowait(item)
        async with aclosing(with_heartbeat(source.items(), HOUR, "beat")) as stream:
            assert await anext(stream) == "a"
            for _ in range(5):
                await asyncio.sleep(0)
            assert source.queue.qsize() == 2
        assert source.closed

    run(main())


def test_an_error_of_the_source_is_passed_on():
    async def main():
        source = Source()
        source.queue.put_nowait("a")
        source.queue.put_nowait(OSError("lost"))
        stream = with_heartbeat(source.items(), HOUR, "beat")
        assert await anext(stream) == "a"
        with pytest.raises(OSError, match="lost"):
            await anext(stream)
        assert source.closed

    run(main())


def test_leaving_during_a_silence_closes_the_source():
    async def main():
        source = Source()
        async with aclosing(with_heartbeat(source.items(), SOON, "beat")) as stream:
            assert await anext(stream) == "beat"
            assert not source.closed
        assert source.closed and source.cancelled == 1

    run(main())


def test_cancelling_the_consumer_closes_the_source():
    async def main():
        source = Source()
        reading = asyncio.Event()

        async def consume():
            async with aclosing(with_heartbeat(source.items(), HOUR, "beat")) as stream:
                reading.set()
                await anext(stream)

        task = asyncio.ensure_future(consume())
        await reading.wait()
        for _ in range(5):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert source.closed and source.cancelled == 1

    run(main())


def test_an_iterator_that_cannot_be_closed():
    class Plain:
        left = 2

        def __aiter__(self):
            return self

        async def __anext__(self):
            if not self.left:
                raise StopAsyncIteration
            self.left -= 1
            return self.left

    async def main():
        assert [item async for item in with_heartbeat(Plain(), HOUR, -1)] == [1, 0]
        for interval in (0, -1):
            with pytest.raises(ValueError):
                await anext(with_heartbeat(Plain(), interval, -1))

    run(main())
