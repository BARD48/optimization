import asyncio
import random
from contextlib import aclosing

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.suspend_then_judge import SuspendThenJudge, baseline


class Source:
    def __init__(self, count, pause=1.0, error_at=None):
        self.count, self.pause, self.error_at = count, pause, error_at
        self.read = 0
        self.closed = False

    async def __call__(self):
        try:
            for number in range(self.count):
                await asyncio.sleep(self.pause)
                if number == self.error_at:
                    raise OSError("broke")
                self.read += 1
                yield number
        finally:
            self.closed = True


class Judge:
    """Answers with the next of ``plan``: (seconds, verdict or exception)."""

    def __init__(self, *plan):
        self.plan = list(plan)
        self.seen = []
        self.cancelled = 0

    async def __call__(self, evidence):
        self.seen.append(evidence)
        seconds, verdict = self.plan.pop(0)
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        if isinstance(verdict, Exception):
            raise verdict
        return verdict


def run(body):
    run_virtual(body, strict=True, start=0)


async def read(control, source, at=None):
    """Read all; ``at`` maps an item to what is done when it has arrived. Returns items, times."""
    loop = asyncio.get_running_loop()
    items, times = [], []
    async with aclosing(control.deliver(source())) as stream:
        async for item in stream:
            items.append(item)
            times.append(loop.time())
            if at and item in at:
                at[item](control)
    return items, times


def test_a_rejected_signal_goes_on_at_the_same_position():
    async def body():
        judge, source = Judge((5, False)), Source(5)
        control = SuspendThenJudge(judge, limit=10)
        items, times = await read(control, source, {1: lambda c: c.signal("cough")})
        assert items == [0, 1, 2, 3, 4]
        assert times == [1, 2, 8, 9, 10]  # suspended from 2 to 7, no read started meanwhile
        assert not control.cancelled and control.counts.rejected == 1 and source.closed

    run(body())


def test_an_item_whose_read_was_under_way_is_held_and_delivered_on_resume():
    async def body():
        control = SuspendThenJudge(Judge((5, False)), limit=10)
        source = Source(3)

        def later(c):
            asyncio.get_running_loop().call_later(0.5, c.signal, "cough")

        items, times = await read(control, source, {0: later})
        assert items == [0, 1, 2] and times == [1, 6.5, 7.5]

    run(body())


def test_a_confirmed_signal_cancels_for_good():
    async def body():
        judge, source = Judge((5, True)), Source(9)
        control = SuspendThenJudge(judge, limit=10)
        items, _ = await read(control, source, {1: lambda c: c.signal("stop")})
        assert items == [0, 1] and control.cancelled and source.closed
        assert source.read <= 3  # nothing read ahead
        assert not control.signal("more")

    run(body())


@pytest.mark.parametrize(
    ("plan", "count", "lasted"),
    [((100, True), "late", 4), ((1, OSError("no")), "failed", 1), ((1, "yes"), "rejected", 1)],
)
def test_a_late_failed_or_unclear_verdict_resumes(plan, count, lasted):
    async def body():
        judge = Judge(plan)
        control = SuspendThenJudge(judge, limit=4)
        items, times = await read(control, Source(3), {0: lambda c: c.signal("hm")})
        assert items == [0, 1, 2] and times[1] == 2 + lasted
        assert getattr(control.counts, count) == 1
        assert judge.cancelled == (count == "late")

    run(body())


def test_longer_evidence_is_judged_again_a_limited_number_of_times():
    async def body():
        judge = Judge((2, False), (2, False), (2, True))
        control = SuspendThenJudge(judge, limit=10, rounds=2)

        async def talk():
            await asyncio.sleep(1.5)
            for words in ("a", "a b", "a b c", "a b c d", "a b c d e"):
                control.signal(words)
                await asyncio.sleep(1)

        speaking = asyncio.create_task(talk())
        items, times = await read(control, Source(4))
        await speaking
        assert judge.seen == ["a", "a b c"]  # then the rounds are used up
        assert items == [0, 1, 2, 3] and times[1] == 5.5  # read since 1, held during 2 limits
        assert not control.cancelled
        control.end_signal()

    run(body())


def test_the_second_round_can_confirm():
    async def body():
        judge = Judge((2, False), (2, True))
        control = SuspendThenJudge(judge, limit=10)

        def speak(c):
            c.signal("wait")
            asyncio.get_running_loop().call_later(1, c.signal, "wait, stop")

        items, _ = await read(control, Source(9), {0: speak})
        assert items == [0] and control.cancelled and judge.seen == ["wait", "wait, stop"]

    run(body())


def test_a_signal_after_the_end_of_an_earlier_one_starts_afresh():
    async def body():
        judge = Judge((1, False), (1, False))
        control = SuspendThenJudge(judge, limit=10, rounds=1)

        def again(c):
            assert not c.signal("still the same")
            c.end_signal()
            assert c.signal("a new one")

        items, _ = await read(control, Source(5), {0: lambda c: c.signal("x"), 2: again})
        assert items == [0, 1, 2, 3, 4] and len(judge.seen) == 2

    run(body())


def test_a_short_real_signal_still_counts_but_a_withdrawn_one_does_not():
    async def body():
        control = SuspendThenJudge(Judge((3, True)), limit=10)
        items, _ = await read(control, Source(5), {0: lambda c: (c.signal("!"), c.end_signal())})
        assert items == [0] and control.cancelled

        judge = Judge((3, True))
        control = SuspendThenJudge(judge, limit=10)

        def cough(c):
            c.signal("cough")
            asyncio.get_running_loop().call_later(1, c.withdraw)

        items, times = await read(control, Source(3), {0: cough})
        assert items == [0, 1, 2] and times[1] - times[0] == 2 and not control.cancelled
        assert control.counts.withdrawn == 1 and judge.cancelled == 1

    run(body())


@pytest.mark.parametrize("error_at", [None, 1])
def test_a_verdict_for_an_output_that_has_ended_is_ignored(error_at):
    async def body():
        judge = Judge((50, True))
        control = SuspendThenJudge(judge, limit=100)
        source = Source(1 if error_at is None else 3, error_at=error_at)
        stream = control.deliver(source())
        assert await anext(stream) == 0
        following = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.5)
        control.signal("late")  # the last read is already under way
        with pytest.raises(StopAsyncIteration if error_at is None else OSError):
            await following
        assert not control.cancelled and not control.suspended and judge.cancelled <= 1
        assert not control.signal("after the end")
        await asyncio.sleep(100)
        assert not control.cancelled

    run(body())


def test_cancelling_the_consumer_ends_everything():
    async def body():
        judge, source = Judge((50, True)), Source(5)
        control = SuspendThenJudge(judge, limit=100)
        reading = asyncio.create_task(read(control, source, {0: lambda c: c.signal("x")}))
        await asyncio.sleep(10)
        assert control.suspended
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        assert source.closed and judge.cancelled == 1

    run(body())


@pytest.mark.parametrize("seed", range(60))
def test_random_signals_never_lose_or_repeat_an_item(seed):
    async def body():
        pick = random.Random(seed)

        async def judge(evidence):
            await asyncio.sleep(pick.choice([0.3, 2.5, 7]))
            if pick.random() < 0.2:
                raise OSError("no")
            return pick.random() < 0.1

        control = SuspendThenJudge(judge, limit=4, rounds=2)

        async def disturb():
            while True:
                await asyncio.sleep(pick.uniform(0.1, 5))
                action = pick.choice(["signal", "signal", "end_signal", "withdraw"])
                control.signal("x") if action == "signal" else getattr(control, action)()

        noise = asyncio.create_task(disturb())
        items, _ = await read(control, Source(30, pause=0.7))
        noise.cancel()
        await asyncio.gather(noise, return_exceptions=True)
        assert items == list(range(len(items)))
        assert len(items) == 30 or control.cancelled
        assert control.cancelled == (control.counts.confirmed == 1)

    run(body())


def test_the_baseline_and_the_arguments():
    async def body():
        control = baseline.CancelWhenJudged(Judge((2.5, True)), limit=10)
        items, _ = await read(control, Source(9), {0: lambda c: c.signal("x")})
        assert items == [0, 1, 2] and control.cancelled
        once = SuspendThenJudge(Judge())
        await read(once, Source(1))
        with pytest.raises(RuntimeError):
            await read(once, Source(1))
        for options in ({"limit": 0}, {"rounds": 0}):
            with pytest.raises(ValueError):
                SuspendThenJudge(Judge(), **options)

    run(body())
