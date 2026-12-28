import asyncio
import random

import pytest

from velopt.io.adaptive_poll import Poller, PollSchedule
from velopt.io.adaptive_poll.baseline import FixedSchedule
from velopt.io.adaptive_poll.benchmark import _adaptive, _events, simulate


def test_pauses_grow_to_the_limit_and_start_again():
    schedule = PollSchedule(1, 10, growth=2, jitter=0)
    assert [schedule.after(False) for _ in range(6)] == [1, 2, 4, 8, 10, 10]
    assert [schedule.after(found) for found in (True, True, False, False)] == [1, 1, 2, 4]
    schedule.reset()
    assert schedule.after(False) == 1


def test_jitter_only_shortens_and_stays_in_its_share():
    schedule = PollSchedule(1, 10, jitter=0.2, random=random.Random(5).random)
    pauses = [schedule.after(False) for _ in range(500)][10:]
    assert 8 <= min(pauses) < 8.1 and 9.9 < max(pauses) <= 10


@pytest.mark.parametrize(
    ("arguments", "options"),
    [
        ((0, 1), {}),
        ((2, 1), {}),
        ((1, 2), {"growth": 1}),
        ((1, 2), {"jitter": 1}),
        ((1, 2), {"jitter": -0.1}),
    ],
)
def test_wrong_numbers(arguments, options):
    with pytest.raises(ValueError):
        PollSchedule(*arguments, **options)


def test_fewer_polls_and_a_shorter_wait_than_a_fixed_interval():
    events = _events(24)
    fixed, adaptive = simulate(events, FixedSchedule(5)), simulate(events, _adaptive())
    assert adaptive.found == fixed.found == list(range(len(events)))
    assert adaptive.polls < fixed.polls * 0.6
    assert adaptive.mean_wait < fixed.mean_wait


class World:
    """A check that takes as many steps as it is told, and sleeps that end when the test says."""

    def __init__(self, found=()):
        self.found = list(found)
        self.polls = self.inside = self.most = 0
        self.pauses, self.sleepers = [], []
        self.gate = asyncio.Event()
        self.gate.set()

    async def check(self):
        self.inside += 1
        self.most = max(self.most, self.inside)
        self.polls += 1
        try:
            await self.gate.wait()
        finally:
            self.inside -= 1
        return self.found.pop(0) if self.found else False

    async def sleep(self, pause):
        self.pauses.append(pause)
        self.sleepers.append(asyncio.get_running_loop().create_future())
        await self.sleepers[-1]

    async def time_passes(self):
        self.sleepers[-1].set_result(None)
        await settle()


async def settle():
    for _ in range(10):
        await asyncio.sleep(0)


def scenario(play, found=()):
    async def main():
        before = asyncio.all_tasks()
        world = World(found)
        poller = Poller(world.check, PollSchedule(1, 10, jitter=0), sleep=world.sleep)
        running = asyncio.ensure_future(poller.run())
        try:
            await play(world, poller, running)
        finally:
            running.cancel()
            await asyncio.wait({running})
        assert asyncio.all_tasks() <= before
        assert world.most <= 1 and world.inside == 0

    asyncio.run(asyncio.wait_for(main(), 5))


def test_it_follows_the_schedule():
    async def play(world, poller, running):
        with poller.watching():
            await settle()
            for _ in range(4):
                await world.time_passes()
            assert world.pauses == [1, 1, 2, 4, 1]
            assert world.polls == 5

    scenario(play, [False, True, False, False, True])


def test_nobody_watching_means_no_polls():
    async def play(world, poller, running):
        await settle()
        poller.wake()
        await settle()
        assert world.polls == 0
        with poller.watching():
            await settle()
            with poller.watching():
                await settle()
            assert world.polls == 1
        await world.time_passes()
        poller.wake()
        await settle()
        assert world.polls == 1
        with poller.watching():
            await settle()
            assert world.polls == 2

    scenario(play)


def test_a_new_watcher_does_not_wait_for_an_old_pause():
    async def play(world, poller, running):
        with poller.watching():
            await settle()
            await world.time_passes()
        assert world.polls == 2
        with poller.watching():
            await settle()
            assert world.polls == 3 and world.pauses == [1, 2, 1]

    scenario(play)


def test_waking_during_a_poll_gives_one_more_after_it():
    async def play(world, poller, running):
        with poller.watching():
            await settle()
            await world.time_passes()
            world.gate.clear()
            poller.wake()
            await settle()
            assert world.polls == 3 and world.inside == 1
            poller.wake()
            poller.wake()
            await settle()
            assert world.polls == 3
            world.gate.set()
            await settle()
            assert world.polls == 4

    scenario(play)


def test_an_error_ends_the_run_and_it_can_start_again():
    async def main():
        async def broken():
            raise OSError("down")

        poller = Poller(broken, PollSchedule(1, 2))
        with poller.watching():
            for _ in range(2):
                with pytest.raises(OSError):
                    await poller.run()

    asyncio.run(asyncio.wait_for(main(), 5))


def test_two_runs_at_once_are_refused():
    async def play(world, poller, running):
        await settle()
        with pytest.raises(RuntimeError):
            await poller.run()
        with poller.watching():
            await settle()
            assert world.polls == 1

    scenario(play)


def test_cancelling_during_a_check():
    async def play(world, poller, running):
        world.gate.clear()
        with poller.watching():
            await settle()
            assert world.inside == 1
            running.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running

    scenario(play)
