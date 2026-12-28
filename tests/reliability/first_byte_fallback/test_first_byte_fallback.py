import asyncio

import pytest

from velopt.reliability.first_byte_fallback import (
    NoSource,
    stream_with_fallback,
    stream_with_fallback_async,
)
from velopt.reliability.first_byte_fallback.baseline import stream_with_retry


class Source:
    """Gives ``items`` and then ends, or raises ``error``. Knows whether it was closed."""

    def __init__(self, items, error=None, *, error_on_open=False, error_on_close=False):
        self.items, self.error, self.error_on_open = list(items), error, error_on_open
        self.error_on_close = error_on_close
        self.opened = self.closed = 0

    def __call__(self):
        self.opened += 1
        if self.error_on_open:
            raise self.error
        self._left = iter(self.items)
        return self

    def __iter__(self):
        return self

    __aiter__ = __iter__

    def __next__(self):
        for item in self._left:
            return item
        if self.error:
            raise self.error
        raise StopIteration

    async def __anext__(self):
        await asyncio.sleep(0)
        try:
            return next(self)
        except StopIteration:
            raise StopAsyncIteration from None

    def close(self):
        self.closed += 1
        if self.error_on_close:
            raise OSError("close failed")

    async def aclose(self):
        self.close()


def read(sources, **options):
    with stream_with_fallback(sources, **options) as stream:
        return list(stream), stream


def read_async(sources, **options):
    async def main():
        async with stream_with_fallback_async(sources, **options) as stream:
            return [item async for item in stream], stream

    return asyncio.run(asyncio.wait_for(main(), 10))


both = pytest.mark.parametrize("read", [read, read_async])
DOWN = ConnectionResetError("down")


@both
@pytest.mark.parametrize("position", range(5))
def test_a_failure_leads_on_only_before_the_first_item(read, position):
    first, second = Source("abcd"[:position], DOWN), Source("xyz")
    items, stream = read([first, second])
    if position == 0:
        assert items == list("xyz")
        assert (stream.complete, stream.source, stream.error) == (True, 1, None)
        assert stream.passed_over == [DOWN]
        stream.raise_if_incomplete()
    else:
        assert items == list("abcd"[:position]) and second.opened == 0
        assert (stream.complete, stream.source, stream.error) == (False, 0, DOWN)
        with pytest.raises(ConnectionResetError):
            stream.raise_if_incomplete()
    assert first.closed == first.opened == 1 and second.closed == second.opened


def test_the_usual_way_mixes():
    assert "".join(stream_with_retry([Source("ab", DOWN), Source("xyz")])) == "abxyz"


@both
def test_a_working_source_is_the_only_one_opened(read):
    first, second = Source("ab"), Source("xy")
    items, stream = read([first, second])
    assert items == ["a", "b"] and stream.complete and second.opened == 0


@both
@pytest.mark.parametrize("on_open", [True, False])
def test_other_errors_before_the_first_item_reach_the_caller(read, on_open):
    first, second = Source("", ValueError("bad request"), error_on_open=on_open), Source("xy")
    with pytest.raises(ValueError, match="bad request"):
        read([first, second])
    assert second.opened == 0 and first.closed == (0 if on_open else 1)


@both
def test_other_errors_after_the_first_item_mark_the_stream(read):
    items, stream = read([Source("a", ValueError("broken row")), Source("xy")])
    assert items == ["a"] and not stream.complete and isinstance(stream.error, ValueError)


@both
def test_the_caller_says_what_unavailable_means(read):
    class Busy(Exception):
        pass

    items, stream = read([Source("", Busy()), Source("xy")], unavailable=(Busy,))
    assert items == ["x", "y"] and stream.source == 1
    with pytest.raises(ConnectionResetError):
        read([Source("", DOWN), Source("xy")], unavailable=(Busy,))


@both
def test_an_empty_answer_is_an_answer(read):
    items, stream = read([Source(""), Source("xy")])
    assert (items, stream.complete, stream.source) == ([], True, 0)


@both
def test_no_source_left(read):
    sources = [Source("", DOWN, error_on_open=True), Source("", TimeoutError()), Source("", DOWN)]
    with pytest.raises(NoSource) as caught:
        read(sources)
    assert [type(e) for e in caught.value.errors] == [type(s.error) for s in sources]
    assert [s.opened for s in sources] == [1, 1, 1] and [s.closed for s in sources] == [0, 1, 1]
    with pytest.raises(ValueError):
        read([])


@both
def test_an_error_while_closing_changes_nothing(read):
    first, second = Source("", DOWN, error_on_close=True), Source("xy", error_on_close=True)
    items, stream = read([first, second])
    assert items == ["x", "y"] and stream.complete


def test_nothing_is_opened_early_and_leaving_early_closes():
    source = Source("abc")
    with stream_with_fallback([source]) as stream:
        assert source.opened == 0
        assert next(stream) == "a"
    assert source.closed == 1 and not stream.complete and stream.error is None
    with pytest.raises(RuntimeError, match="not read to its end"):
        stream.raise_if_incomplete()
    stream.close()
    assert source.closed == 1 and list(stream) == []

    async def main():
        other = Source("abc")
        async with stream_with_fallback_async([other]) as reading:
            assert await anext(reading) == "a"
        await reading.aclose()
        assert other.closed == 1 and not reading.complete

    asyncio.run(asyncio.wait_for(main(), 10))


@pytest.mark.parametrize("given", [0, 2])
def test_cancellation_closes_the_source_and_is_no_reason_to_fall_back(given):
    async def main():
        waiting, closed, received = asyncio.Event(), asyncio.Event(), []

        async def hangs():
            try:
                for number in range(given):
                    yield number
                waiting.set()
                await asyncio.Event().wait()
            finally:
                closed.set()

        spare = Source("xy")

        async def consume():
            async with stream_with_fallback_async([hangs, spare]) as stream:
                async for item in stream:
                    received.append(item)

        task = asyncio.create_task(consume())
        await asyncio.wait_for(waiting.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        assert closed.is_set() and spare.opened == 0 and received == list(range(given))

    asyncio.run(main())


@both
def test_falsy_items_are_items(read):
    items, stream = read([Source([None, 0, ""], DOWN), Source("xy")])
    assert items == [None, 0, ""] and stream.source == 0 and not stream.complete
