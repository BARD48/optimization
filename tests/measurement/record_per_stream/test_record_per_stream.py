import asyncio
import logging
from contextlib import aclosing, closing

import pytest

from velopt.measurement.record_per_stream import StreamRecord, record_iterator, record_stream
from velopt.measurement.record_per_stream.baseline import trace_pieces
from velopt.measurement.record_per_stream.benchmark import SUITE


class Clock:
    def __init__(self):
        self.now = 10.0

    def __call__(self):
        return self.now


class Source:
    """An async stream that moves the clock before each piece and knows whether it was closed."""

    def __init__(self, pieces, clock=None, error=None):
        self.pieces, self.clock, self.error = pieces, clock, error
        self.closed = False

    async def __aiter__(self):
        try:
            for piece in self.pieces:
                if self.clock:
                    self.clock.now += 1
                await asyncio.sleep(0)
                yield piece
            if self.error:
                raise self.error
        finally:
            self.closed = True


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 10))


def test_pieces_pass_unchanged_and_one_record_is_written():
    async def read():
        records, clock = [], Clock()
        pieces = [["a"], ["b", "c"], []]
        stream = record_stream(Source(pieces, clock), records.append, name="x", clock=clock)
        got = [piece async for piece in stream]
        assert all(a is b for a, b in zip(got, pieces, strict=True))
        assert records == [StreamRecord("x", 3, 3, 1.0, 3.0, 3.0, "complete")]

    run(read())


def test_an_error_of_the_source_is_recorded_and_goes_on():
    async def read():
        records, got = [], []
        error = ConnectionError("secret text")
        with pytest.raises(ConnectionError) as caught:
            async for piece in record_stream(Source("ab", error=error), records.append):
                got.append(piece)
        assert caught.value is error and got == ["a", "b"]
        (record,) = records
        assert (record.outcome, record.error, record.pieces) == ("failed", "ConnectionError", 2)

    run(read())


def test_a_reader_that_leaves_closes_the_source():
    async def read():
        records, source = [], Source("abcdef")
        async with aclosing(record_stream(source, records.append)) as stream:
            async for piece in stream:
                if piece == "c":
                    break
            assert records == []
        assert source.closed
        (record,) = records
        assert (record.outcome, record.pieces, record.error) == ("aborted", 3, None)

    run(read())


def test_a_cancelled_reader_is_an_abort():
    async def read():
        records, waiting = [], asyncio.Event()

        async def endless():
            yield "a"
            waiting.set()
            await asyncio.Event().wait()

        async def reader():
            async for _ in record_stream(endless(), records.append):
                pass

        task = asyncio.create_task(reader())
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert [(r.outcome, r.pieces) for r in records] == [("aborted", 1)]

    run(read())


def test_an_empty_stream_has_no_first_piece():
    async def read():
        records = []
        assert [piece async for piece in record_stream(Source(""), records.append)] == []
        assert (records[0].pieces, records[0].first_after, records[0].last_after) == (0, None, None)
        assert records[0].outcome == "complete"

    run(read())


def test_a_failing_emit_does_not_reach_the_reader(caplog):
    async def read():
        def broken(record):
            raise OSError("disk full")

        stream = record_stream(Source("ab"), broken, name="x")
        assert [piece async for piece in stream] == ["a", "b"]

    with caplog.at_level(logging.ERROR):
        run(read())
    assert "'x' was lost" in caplog.text


def test_a_failing_size_is_not_hidden():
    async def read():
        records = []
        with pytest.raises(TypeError):
            async for _ in record_stream(Source([1]), records.append):
                pass
        assert records[0].outcome == "failed" and records[0].error == "TypeError"
        numbers = record_stream(Source([5, 6]), records.append, size=lambda piece: piece)
        assert [piece async for piece in numbers] == [5, 6] and records[1].size == 11

    run(read())


def test_a_source_without_a_close_method():
    class Plain:
        def __init__(self):
            self.left = 3

        def __aiter__(self):
            return self

        async def __anext__(self):
            self.left -= 1
            if self.left < 0:
                raise StopAsyncIteration
            return "x"

    async def read():
        records = []
        assert [piece async for piece in record_stream(Plain(), records.append)] == ["x"] * 3
        async with aclosing(record_stream(Plain(), records.append)) as stream:
            await anext(stream)
        assert [record.outcome for record in records] == ["complete", "aborted"]

    run(read())


def test_streams_at_the_same_time_keep_their_own_numbers():
    async def read():
        records = []

        async def one(size):
            stream = record_stream(Source("x" * size), records.append, name=str(size))
            return [piece async for piece in stream]

        await asyncio.gather(*map(one, range(1, 20)))
        assert {record.name: record.pieces for record in records} == {
            str(size): size for size in range(1, 20)
        }

    run(read())


def test_an_ordinary_iterator():
    records, clock = [], Clock()

    def source(error=None):
        for piece in "abc":
            clock.now += 2
            yield piece
        if error:
            raise error

    assert list(record_iterator(source(), records.append, clock=clock)) == ["a", "b", "c"]
    with pytest.raises(KeyError):
        list(record_iterator(source(KeyError("x")), records.append, clock=clock))
    inner = source()
    with closing(record_iterator(inner, records.append, clock=clock)) as stream:
        next(stream)
    assert [record.outcome for record in records] == ["complete", "failed", "aborted"]
    assert records[0].first_after == 2 and records[0].last_after == 6
    assert inner.gi_frame is None  # closed as well
    assert list(record_iterator([], records.append)) == []


def test_the_usual_way_writes_an_event_for_each_piece():
    async def read():
        events = []
        assert [piece async for piece in trace_pieces(Source("abc"), events.append)] == list("abc")
        assert [event.number for event in events] == [1, 2, 3]

    run(read())
    streams = [["a", "b"], ["c"]]
    pieces, record, none = (variant.run(streams) for variant in SUITE.variants)
    assert SUITE.equivalent(pieces, record) and SUITE.equivalent(pieces, none)
    assert (pieces.records, record.records, none.records) == (3, 2, 0)
