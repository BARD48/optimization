import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.shared_poll import PollFailed, SharedPoller
from velopt.concurrency.shared_poll.benchmark import SUITE


def run(main):
    return run_virtual(main, strict=True)


class Source:
    """Counts its polls. Raises where ``failing`` holds the number of the poll."""

    def __init__(self, takes=0.0, failing=()):
        self.polls, self.running, self.cancelled = 0, 0, 0
        self.takes, self.failing = takes, failing

    async def __call__(self):
        self.polls += 1
        number = self.polls
        assert self.running == 0, "two polls at the same time"
        self.running += 1
        try:
            await asyncio.sleep(self.takes)
        except asyncio.CancelledError:
            self.cancelled += 1
            await asyncio.sleep(self.takes / 2)
            raise
        finally:
            self.running -= 1
        if number in self.failing:
            raise OSError(f"poll {number}")
        return number


@pytest.mark.parametrize("seed", range(6))
def test_watchers_come_and_go_and_see_ever_newer_values(seed):
    async def main():
        pick, now = random.Random(seed), asyncio.get_running_loop().time
        source = Source(takes=0.1)
        poller = SharedPoller(source, 1.0)
        watched = 0.0

        async def watcher():
            nonlocal watched
            await asyncio.sleep(pick.uniform(0, 40))
            start, last = now(), 0
            async with poller.watch() as states:
                for _ in range(pick.randint(0, 5)):
                    asked = now()
                    state = await states.next()
                    assert state > last and now() - asked <= 1.2 + 1e-6
                    last = state
                    await asyncio.sleep(pick.choice((0, 0, 0.5, 5)))
            watched += now() - start

        await asyncio.gather(*(watcher() for _ in range(40)))
        assert poller.watchers == 0 and poller._task.done()
        assert 0 < source.polls <= watched / 1.0 + 41

    run(main())


def test_there_is_one_poll_for_all():
    async def main():
        source = Source()
        poller = SharedPoller(source, 10)

        async def watcher():
            async with poller.watch() as states:
                return [await states.next() for _ in range(4)]

        assert await asyncio.gather(*(watcher() for _ in range(50))) == [[1, 2, 3, 4]] * 50
        assert source.polls == 4

    run(main())


def test_a_new_watcher_gets_the_last_value_at_once():
    async def main():
        loop, source = asyncio.get_running_loop(), Source()
        poller = SharedPoller(source, 100)
        async with poller.watch() as early:
            assert await early.next() == 1
            await asyncio.sleep(50)
            start = loop.time()
            async with poller.watch() as late:
                assert await late.next() == 1 and loop.time() == start
                assert await late.next() == 2
                assert loop.time() == pytest.approx(start + 50)
        assert source.polls == 2

    run(main())


def test_a_slow_watcher_gets_the_latest_and_holds_nobody_up():
    async def main():
        poller = SharedPoller(Source(), 1)

        async def slow(states):
            seen = [await states.next()]
            await asyncio.sleep(5.5)
            return [*seen, await states.next()]

        async def quick(states):
            return [await states.next() for _ in range(6)]

        async with poller.watch() as one, poller.watch() as other:
            assert await asyncio.gather(slow(one), quick(other)) == [[1, 6], [1, 2, 3, 4, 5, 6]]

    run(main())


def test_a_failing_watcher_does_not_affect_the_others():
    async def main():
        poller = SharedPoller(Source(), 1)

        async def failing():
            async with poller.watch() as states:
                raise ValueError(await states.next())

        async def cancelled():
            async with poller.watch() as states, asyncio.timeout(0.5):
                while True:
                    await states.next()

        async def steady():
            async with poller.watch() as states:
                return [await states.next() for _ in range(4)]

        first, second, third = await asyncio.gather(
            failing(), cancelled(), steady(), return_exceptions=True
        )
        assert isinstance(first, ValueError) and isinstance(second, TimeoutError)
        assert third == [1, 2, 3, 4]

    run(main())


def test_an_error_reaches_all_once_and_polling_goes_on():
    async def main():
        poller = SharedPoller(Source(failing={1, 3}), 1)

        async def watcher():
            seen = []
            async with poller.watch() as states:
                for _ in range(4):
                    try:
                        seen.append(await states.next())
                    except PollFailed as error:
                        seen.append((str(error), type(error.__cause__)))
            return seen

        expected = [("OSError: poll 1", OSError), 2, ("OSError: poll 3", OSError), 4]
        assert await asyncio.gather(watcher(), watcher()) == [expected] * 2

    run(main())


def test_a_poll_that_cancels_itself_is_an_error_like_any_other():
    async def main():
        states = iter((asyncio.CancelledError("inner"), "fine"))

        async def poll():
            state = next(states)
            if isinstance(state, BaseException):
                raise state
            return state

        async with SharedPoller(poll, 1).watch() as watch:
            with pytest.raises(PollFailed, match="CancelledError"):
                await watch.next()
            assert await watch.next() == "fine"

    run(main())


def test_the_last_one_to_leave_stops_the_poll_and_its_value_is_forgotten():
    async def main():
        source = Source(takes=4)
        poller = SharedPoller(source, 1)
        async with poller.watch() as one:
            async with poller.watch():
                assert await one.next() == 1
            assert not poller._task.done()
            await asyncio.sleep(2)  # in the middle of the second poll
        assert source.cancelled == 1 and source.running == 0 and poller._task.done()
        await asyncio.sleep(1000)
        assert source.polls == 2
        async with poller.watch() as again:
            assert await again.next() == 3  # not the first one's value

    run(main())


def test_a_poll_that_swallows_its_cancellation_does_not_keep_the_task_alive():
    async def main():
        async def poll():
            try:
                await asyncio.sleep(3)
            except asyncio.CancelledError:
                return "late"

        poller = SharedPoller(poll, 1)
        async with poller.watch():
            await asyncio.sleep(1)
        assert poller._task.done() and poller._outcome is None

    run(main())


def test_who_comes_while_the_old_task_ends_starts_a_new_one_after_it():
    async def main():
        source = Source(takes=4)
        poller = SharedPoller(source, 1)

        async def leaves():
            async with poller.watch():
                await asyncio.sleep(1)

        async def comes():
            await asyncio.sleep(2)  # the cancelled poll needs until 3 for its cleanup
            async with poller.watch() as states:
                return await states.next()

        assert await asyncio.gather(leaves(), comes()) == [None, 2]
        assert source.polls == 2 and source.cancelled == 1

    run(main())


def test_a_watch_that_is_over_says_so_also_to_a_task_that_waits_in_it():
    async def main():
        poller = SharedPoller(Source(takes=5), 1)
        async with poller.watch() as watch:
            waiting = asyncio.create_task(watch.next())
            await asyncio.sleep(1)
        for late in (waiting, watch.next()):
            with pytest.raises(RuntimeError, match="over"):
                await late

    run(main())


def test_none_is_a_value():
    async def main():
        async def poll():
            await asyncio.sleep(0)

        async with SharedPoller(poll, 1).watch() as watch:
            assert await watch.next() is None

    run(main())


@pytest.mark.parametrize("interval", [0, -1, float("nan")])
def test_a_wrong_interval_is_refused(interval):
    with pytest.raises(ValueError, match="interval"):
        SharedPoller(Source(), interval)


def test_the_number_of_polls_does_not_grow_with_the_watchers():
    scene = SUITE.datasets["small"]()
    usual, shared = (variant.run(scene) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, shared)
    assert shared.polls * 5 < usual.polls
