import asyncio
import gc

import pytest

from velopt.io.close_cut_stream import closing_stream
from velopt.io.close_cut_stream.baseline import take


@pytest.fixture(autouse=True)
def without_garbage_collector():
    gc.disable()
    yield
    gc.enable()


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 5))


async def numbers(log, name="source", *, closing=None):
    try:
        for number in range(1000):
            yield number
    finally:
        if closing:
            await closing()
        log.append(name)


async def doubled(source, log):
    try:
        async for number in source:
            yield number * 2
    finally:
        log.append("doubled")


def test_a_bare_loop_leaves_the_producer_open():
    async def main():
        log = []
        source = numbers(log)
        assert await take(source, 3) == [0, 1, 2]
        for _ in range(10):
            await asyncio.sleep(0)
        assert log == []
        await source.aclose()

    run(main())


def test_break_closes_at_once():
    async def main():
        log = []
        source = numbers(log)
        async with closing_stream(source) as stream:
            assert await take(stream, 3) == [0, 1, 2]
            assert log == []
        assert log == ["source"]
        with pytest.raises(StopAsyncIteration):
            await anext(source)

    run(main())


def test_an_error_closes_at_once_and_is_kept():
    async def main():
        log = []
        source = numbers(log)
        with pytest.raises(KeyError):
            async with closing_stream(source) as stream:
                async for number in stream:
                    raise KeyError(number)
        assert log == ["source"]

    run(main())


def test_return_closes_before_the_caller_goes_on():
    async def main():
        log = []
        source = numbers(log)

        async def first():
            async with closing_stream(source) as stream:
                async for number in stream:
                    return number
            return None

        assert await first() == 0 and log == ["source"]

    run(main())


def test_cancellation_closes_with_awaits_in_finally():
    async def main():
        log, started = [], asyncio.Event()

        async def slowly():
            await asyncio.sleep(0)
            log.append("rolled back")

        source = numbers(log, closing=slowly)

        async def consume():
            async with closing_stream(source) as stream:
                async for _ in stream:
                    started.set()
                    await asyncio.Event().wait()

        task = asyncio.ensure_future(consume())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert log == ["rolled back", "source"]

    run(main())


def test_reading_to_the_end_is_fine():
    async def main():
        log = []
        async with closing_stream(numbers(log)) as stream:
            assert len([number async for number in stream]) == 1000
            assert log == ["source"]
        assert log == ["source"]

    run(main())


def test_a_stream_that_was_never_started():
    async def main():
        log = []
        async with closing_stream(numbers(log)):
            pass
        assert log == []  # its finally was never entered

    run(main())


def test_a_chain_is_closed_from_the_reader_to_the_source():
    async def main():
        log = []
        source = numbers(log)
        chain = doubled(source, log)
        async with closing_stream(chain, source) as stream:
            assert await take(stream, 2) == [0, 2]
        assert log == ["doubled", "source"]
        alone, log[:] = numbers(log), []
        async with closing_stream(doubled(alone, log)) as stream:
            await take(stream, 2)
        assert log == ["doubled"]  # this is why the source has to be named
        await alone.aclose()

    run(main())


def test_one_that_fails_to_close_does_not_stop_the_others():
    async def main():
        log = []

        async def fail():
            raise OSError("cannot close")

        async def fail_too():
            raise ValueError

        one = numbers(log, "one", closing=fail)
        two, three = numbers(log, "two", closing=fail_too), numbers(log, "three")
        with pytest.raises(OSError, match="cannot close"):
            async with closing_stream(one, two, three):
                for stream in (one, two, three):
                    await anext(stream)
        assert log == ["three"]

    run(main())


def test_a_cancellation_while_closing_still_closes_the_rest():
    async def main():
        log, closing = [], asyncio.Event()

        async def hang():
            closing.set()
            await asyncio.Event().wait()

        one, two = numbers(log, "one", closing=hang), numbers(log, "two")

        async def consume():
            async with closing_stream(one, two):
                await anext(one)
                await anext(two)

        task = asyncio.ensure_future(consume())
        await closing.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert log == ["two"]

    run(main())


def test_streams_without_aclose():
    class Plain:
        def __aiter__(self):
            return self

        async def __anext__(self):
            return 1

    async def main():
        async with closing_stream(Plain()) as stream:
            assert await take(stream, 2) == [1, 1]
            assert await take(stream, 0) == []

    run(main())
