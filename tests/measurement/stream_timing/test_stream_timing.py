import asyncio
import contextlib
import gc
import random
import threading

import pytest

from velopt.measurement.stream_timing import StreamTimer, StreamTiming, baseline
from velopt.measurement.stream_timing.benchmark import ManualClock


@pytest.fixture
def clock():
    return ManualClock()


def pieces(clock, *steps, closed=None):
    """``steps``: pairs of a pause and an item; an exception as item is raised."""
    try:
        for pause, item in steps:
            clock.now += pause
            if isinstance(item, BaseException):
                raise item
            yield item
    finally:
        if closed is not None:
            closed.append(True)


async def async_pieces(clock, *steps, closed=None):
    for item in pieces(clock, *steps, closed=closed):
        await asyncio.sleep(0)
        yield item


def read(timer, clock, steps, *, how):
    """All items, read through the wrapper with ``for`` or ``async for``."""
    if how == "for":
        return list(timer.timed(pieces(clock, *steps)))

    async def work():
        return [item async for item in timer.timed_async(async_pieces(clock, *steps))]

    return asyncio.run(work())


both = pytest.mark.parametrize("how", ["for", "async for"])


@both
def test_first_gaps_and_end(clock, how):
    timer = StreamTimer(clock=clock)
    items = [object(), object(), object()]
    got = read(timer, clock, [(2.0, items[0]), (0.5, items[1]), (3.5, items[2])], how=how)
    assert all(a is b for a, b in zip(got, items, strict=True))
    assert timer.completed.pop() == StreamTiming(
        "complete", 3, 0, first=2.0, longest_gap=3.5, mean_gap=2.0, held=0.0, total=6.0
    )
    assert not timer.completed and not timer.unfinished


@both
@pytest.mark.parametrize(
    ("steps", "first", "gap"),
    [([], None, None), ([(1.5, "only")], 1.5, None), ([(1.0, None), (2.0, None)], 1.0, 2.0)],
)
def test_streams_of_none_one_and_empty_items(clock, how, steps, first, gap):
    timer = StreamTimer(clock=clock)
    assert read(timer, clock, steps, how=how) == [item for _, item in steps]
    timing = timer.completed[0]
    assert (timing.items, timing.first, timing.longest_gap) == (len(steps), first, gap)
    assert timing.mean_gap == gap


@both
def test_signs_of_life_pass_but_are_no_items(clock, how):
    timer = StreamTimer(clock=clock, is_item=bool)
    steps = [(1.0, ""), (1.0, ""), (1.0, "a"), (1.0, ""), (1.0, "b"), (1.0, "")]
    assert read(timer, clock, steps, how=how) == ["", "", "a", "", "b", ""]
    timing = timer.completed[0]
    assert (timing.items, timing.signs_of_life) == (2, 4)
    assert (timing.first, timing.longest_gap, timing.total) == (3.0, 2.0, 6.0)


@both
def test_only_signs_of_life_is_a_stream_without_a_start(clock, how):
    timer = StreamTimer(clock=clock, is_item=bool)
    read(timer, clock, [(1.0, ""), (1.0, "")], how=how)
    assert timer.completed[0].first is None and timer.completed[0].total == 2.0


def test_figures_agree_with_a_list_of_all_arrivals(clock):
    pick, timer = random.Random(3), StreamTimer(clock=clock)
    for _ in range(50):
        pauses = [pick.randrange(1, 64) / 8 for _ in range(pick.randrange(2, 40))]
        list(timer.timed(pieces(clock, *((pause, 0) for pause in pauses))))
        timing = timer.completed[-1]
        assert (timing.first, timing.total) == (pauses[0], sum(pauses))
        assert timing.longest_gap == max(pauses[1:])
        assert timing.mean_gap == pytest.approx(sum(pauses[1:]) / (len(pauses) - 1))


def test_the_time_begins_with_the_call_and_not_with_the_first_read(clock):
    timer = StreamTimer(clock=clock)
    stream = timer.timed(pieces(clock, (1.0, "a")))
    clock.now += 4.0
    assert list(stream) == ["a"]
    assert timer.completed[0].first == 5.0


@both
def test_a_slow_reader_is_not_blamed_on_the_stream(clock, how):
    timer = StreamTimer(clock=clock)
    steps = [(1.0, "a"), (1.0, "b"), (1.0, "c")]
    if how == "for":
        for _ in timer.timed(pieces(clock, *steps)):
            clock.now += 10.0
    else:

        async def work():
            async for _ in timer.timed_async(async_pieces(clock, *steps)):
                clock.now += 10.0

        asyncio.run(work())
    timing = timer.completed[0]
    assert (timing.held, timing.total, timing.longest_gap) == (30.0, 33.0, 11.0)


@both
def test_an_error_of_the_source_passes_through_and_is_kept_apart(clock, how):
    timer, error = StreamTimer(clock=clock), KeyError("own")
    with pytest.raises(KeyError) as caught:
        read(timer, clock, [(1.0, "a"), (2.0, error)], how=how)
    assert caught.value is error
    timing = timer.unfinished[0]
    assert (timing.outcome, timing.items, timing.total) == ("failed", 1, 3.0)
    assert not timer.completed


def test_what_is_not_a_stream_fails_as_without_the_timer(clock):
    timer = StreamTimer(clock=clock)
    with pytest.raises(TypeError):
        next(timer.timed(7))
    assert timer.unfinished[0].outcome == "failed"


@pytest.mark.parametrize("how", ["close", "drop"])
def test_a_reader_that_leaves_has_abandoned_the_stream(clock, how):
    timer, closed = StreamTimer(clock=clock), []
    stream = timer.timed(pieces(clock, (1.0, "a"), (1.0, "b"), closed=closed))
    assert next(stream) == "a"
    if how == "close":
        stream.close()
    else:
        del stream
        gc.collect()
    timing = timer.unfinished[0]
    assert (timing.outcome, timing.items, timing.total) == ("abandoned", 1, 1.0)
    assert closed == [True] and not timer.completed


def test_leaving_an_async_stream_closes_it(clock):
    timer, closed = StreamTimer(clock=clock), []

    async def work():
        source = async_pieces(clock, (1.0, "a"), (1.0, "b"), closed=closed)
        async with contextlib.aclosing(timer.timed_async(source)) as stream:
            async for _ in stream:
                break
        assert closed == [True]

    asyncio.run(work())
    assert timer.unfinished[0].outcome == "abandoned"


def test_a_cancelled_reader_has_abandoned_the_stream(clock):
    timer, closed = StreamTimer(clock=clock), []

    async def endless():
        try:
            yield "a"
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    async def reader(started):
        async for _ in timer.timed_async(endless()):
            started.set()

    async def work():
        started = asyncio.Event()
        task = asyncio.create_task(reader(started))
        await asyncio.wait_for(started.wait(), 10)
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed == [True]

    asyncio.run(work())
    assert [timing.outcome for timing in timer.unfinished] == ["abandoned"]


def test_an_iterator_that_is_no_generator_is_left_open(clock, tmp_path):
    file = tmp_path / "lines"
    file.write_text("one\ntwo\n")
    with open(file) as lines:
        stream = StreamTimer(clock=clock).timed(lines)
        assert next(stream) == "one\n"
        stream.close()
        assert not lines.closed


def test_the_return_value_of_a_generator_arrives():
    def source():
        yield 1
        return "the end"

    def outer():
        return (yield from StreamTimer().timed(source()))

    stream = outer()
    assert next(stream) == 1
    with pytest.raises(StopIteration) as stop:
        next(stream)
    assert stop.value.value == "the end"


def test_only_the_last_timings_are_kept(clock):
    timer = StreamTimer(clock=clock, keep=3)
    for number in range(5):
        list(timer.timed(pieces(clock, (float(number), "x"))))
    assert [timing.total for timing in timer.completed] == [2.0, 3.0, 4.0]
    with pytest.raises(ValueError, match="keep"):
        StreamTimer(keep=0)


def test_many_streams_side_by_side_do_not_mix():
    timer = StreamTimer()

    async def numbers(count):
        for number in range(count):
            await asyncio.sleep(0)
            yield number

    async def read_all(count):
        return [n async for n in timer.timed_async(numbers(count))]

    async def work():
        return await asyncio.gather(*(read_all(count) for count in range(20)))

    assert asyncio.run(work()) == [list(range(count)) for count in range(20)]
    assert sorted(timing.items for timing in timer.completed) == list(range(20))

    threads = [
        threading.Thread(target=lambda n=n: list(timer.timed(range(n)))) for n in range(20, 30)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert sorted(timing.items for timing in timer.completed) == list(range(30))


def test_one_duration_mixes_the_left_streams_with_the_complete_ones(clock):
    timer = baseline.TotalTimer(clock=clock)
    list(timer.timed(pieces(clock, (4.0, "a"), (4.0, "b"))))
    left = timer.timed(pieces(clock, (1.0, "a"), (7.0, "b")))
    next(left)
    left.close()
    assert timer.seconds == [8.0, 1.0]
