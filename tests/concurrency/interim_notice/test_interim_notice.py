import asyncio
import itertools
import random
from contextlib import aclosing

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.interim_notice import InterimNotices, Notice, baseline


class Writer:
    def __init__(self, seconds=1.0, error=None):
        self.seconds, self.error = seconds, error
        self.asked = []
        self.cancelled = []

    async def __call__(self, step):
        self.asked.append(step)
        try:
            await asyncio.sleep(self.seconds)
        except asyncio.CancelledError:
            self.cancelled.append(step)
            raise
        if self.error:
            raise self.error
        return f"about {step} ({len(self.asked)})"


def work(*plan, closed=None):
    """``plan``: pairs of (seconds of silence, item)."""

    async def source():
        try:
            for seconds, item in plan:
                await asyncio.sleep(seconds)
                yield item
        finally:
            if closed is not None:
                closed.append(True)

    return source()


def run(body):
    run_virtual(body, strict=True, start=0)


async def heard(notices, source):
    loop = asyncio.get_running_loop()
    start, out = loop.time(), []
    async with aclosing(notices.watch(source)) as stream:
        async for item in stream:
            text = item.text if isinstance(item, Notice) else item
            out.append((round(loop.time() - start, 3), text))
    return out


def test_a_long_silence_gets_notices_at_the_given_distances():
    async def body():
        writer = Writer()
        notices = InterimNotices(writer, after=3, ask_after=1, gap=4, most=3)
        notices.step("search")
        out = await heard(notices, work((20, "answer"), (10, "more")))
        assert out == [
            (3, "about search (1)"),
            (7, "about search (2)"),
            (11, "about search (3)"),
            (20, "answer"),
            (30, "more"),
        ]
        assert notices.counts.written == 3 and len(writer.asked) == 3

    run(body())


@pytest.mark.parametrize("ask_after", [0, 1])
def test_a_quick_answer_gets_none(ask_after):
    async def body():
        writer = Writer(seconds=5)
        notices = InterimNotices(writer, after=3, ask_after=ask_after, fixed=("wait",))
        closed = []
        assert await heard(notices, work((0.5, "answer"), closed=closed)) == [(0.5, "answer")]
        assert writer.cancelled == writer.asked and len(writer.asked) == (ask_after == 0)
        assert closed == [True]

    run(body())


@pytest.mark.parametrize(
    ("writer", "count"),
    [(Writer(seconds=100), "late"), (Writer(error=OSError("x")), "failed")],
)
def test_fixed_texts_stand_in_and_take_turns(writer, count):
    async def body():
        notices = InterimNotices(writer, after=2, gap=2, most=4, fixed=("a", "b"))
        out = await heard(notices, work((100, "answer")))
        assert [text for _, text in out] == ["a", "b", "a", "b", "answer"]
        assert [at for at, _ in out] == [2, 4, 6, 8, 100]
        assert getattr(notices.counts, count) == 4 and notices.counts.fixed == 4

    run(body())


def test_one_fixed_text_is_not_repeated_and_nothing_is_said_instead():
    async def body():
        out = await heard(InterimNotices(after=2, gap=2, fixed=("a",)), work((100, "answer")))
        assert out == [(2, "a"), (100, "answer")]
        out = await heard(InterimNotices(after=2), work((100, "answer")))
        assert out == [(100, "answer")]

    run(body())


@pytest.mark.parametrize("check", [lambda text: False, lambda text: 1 / 0])
def test_the_check_can_turn_a_statement_down(check):
    async def body():
        notices = InterimNotices(Writer(), after=2, accept=check, most=1, fixed=("fixed",))
        out = await heard(notices, work((5, "answer")))
        assert out == [(2, "fixed"), (5, "answer")] and notices.counts.rejected == 1

    run(body())


def test_a_statement_about_an_earlier_step_is_never_said():
    async def body():
        writer = Writer(seconds=1)
        notices = InterimNotices(writer, after=4, ask_after=0, most=1)

        async def source():
            notices.step("one")
            await asyncio.sleep(2.5)
            notices.step("two")
            await asyncio.sleep(2)
            yield "answer"

        out = await heard(notices, source())
        assert out == [(4, "about two (2)"), (4.5, "answer")]
        assert writer.asked == ["one", "two"]  # the first was ready, and was thrown away

    run(body())


def test_output_on_its_way_and_output_already_begun_stop_the_notices():
    async def body():
        notices = InterimNotices(after=2, gap=1, fixed=("a", "b"))

        async def source():
            await asyncio.sleep(1)
            notices.output_begins()
            await asyncio.sleep(9)
            yield "first"

        assert await heard(notices, source()) == [(10, "first")]

        between = InterimNotices(after=2, gap=1, most=2, fixed=("a", "b"), only_before_output=False)
        out = await heard(between, work((1, "x"), (3.5, "y")))
        assert out == [(1, "x"), (3, "a"), (4, "b"), (4.5, "y")]

    run(body())


def test_an_item_that_is_due_with_a_notice_comes_alone():
    async def body():
        notices = InterimNotices(after=2, fixed=("a",))
        assert await heard(notices, work((2, "answer"))) == [(2, "answer")]

    run(body())


def test_errors_of_the_source_and_a_cancelled_consumer_end_everything():
    async def body():
        async def broken():
            await asyncio.sleep(5)
            raise OSError("broke")
            yield

        with pytest.raises(OSError):
            await heard(InterimNotices(Writer(100), after=1, fixed=("a",)), broken())

        writer, closed = Writer(seconds=100), []
        notices = InterimNotices(writer, after=50)
        reading = asyncio.create_task(heard(notices, work((100, "x"), closed=closed)))
        await asyncio.sleep(10)
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        assert writer.cancelled == [""] and closed == [True]
        with pytest.raises(RuntimeError):
            await heard(notices, work())

    run(body())


@pytest.mark.parametrize("seed", range(60))
def test_random_work_keeps_the_output_its_times_and_the_limits(seed):
    async def body():
        pick = random.Random(seed)
        plan = [(pick.choice([0, 0.5, 3, 12]), f"item {n}") for n in range(pick.randint(0, 6))]
        options = {"after": 2, "ask_after": 0.5, "gap": 3, "most": 2}
        writer = Writer(seconds=pick.choice([0.1, 1.5, 8]))
        notices = InterimNotices(
            writer, fixed=("a", "b"), only_before_output=pick.random() < 0.5, **options
        )
        start = asyncio.get_running_loop().time()
        with_notices = await heard(notices, work(*plan))
        assert asyncio.get_running_loop().time() - start == pytest.approx(sum(s for s, _ in plan))
        plain = [(at, text) for at, text in with_notices if text.startswith("item")]
        assert [text for _, text in plain] == [item for _, item in plan]
        assert [at for at, _ in plain] == pytest.approx(
            [sum(s for s, _ in plan[: n + 1]) for n in range(len(plan))]
        )
        said = [(at, text) for at, text in with_notices if not text.startswith("item")]
        assert len(said) <= 2
        assert all(later[0] - sooner[0] >= 3 for sooner, later in itertools.pairwise(said))
        for at, _ in said:
            before = [t for t, _ in plain if t <= at]
            assert at - (before[-1] if before else 0) >= 2 - 1e-6

    run(body())


def test_the_baseline_and_the_arguments():
    async def body():
        assert [item async for item in baseline.silently(work((1, "a")))] == ["a"]

    run(body())
    for options in ({"after": 0}, {"ask_after": 9}, {"gap": 0}, {"most": -1}):
        with pytest.raises(ValueError):
            InterimNotices(**options)
