import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.waiting_room import RoomFull, StartTooLate, WaitingRoom


def run(main):
    return run_virtual(main, strict=True)


def make(**options):
    return WaitingRoom(clock=asyncio.get_running_loop().time, **options)


def test_positions_estimates_and_the_order_of_the_turns():
    async def main():
        room, order = make(places=2, waiting=9, expected=10), []
        places = [room.enter() for _ in range(6)]
        assert [place.position for place in places] == [0, 0, 1, 2, 3, 4]
        assert [place.estimate for place in places] == [0, 0, 5, 10, 15, 20]
        assert (room.running, room.waiting) == (2, 4)

        async def use(number):
            async with places[number]:
                order.append(number)
                await asyncio.sleep(1)

        await asyncio.gather(*(use(number) for number in reversed(range(6))))
        assert sorted(order[:2]) == [0, 1] and order[2:] == [2, 3, 4, 5]
        assert (room.running, room.waiting) == (0, 0)

    run(main())


def test_a_full_line_refuses_before_any_work():
    async def main():
        room = make(places=1, waiting=2)
        places = [room.enter() for _ in range(3)]
        with pytest.raises(RoomFull, match="1 are running and 2 are waiting"):
            room.enter()
        places[1].leave()
        assert places[2].position == 1
        room.enter()  # there is room again
        with pytest.raises(RoomFull):
            room.enter()
        no_line = make(places=1, waiting=0)
        no_line.enter()
        with pytest.raises(RoomFull):
            no_line.enter()

    run(main())


def test_a_start_that_cannot_be_in_time_is_refused_at_once():
    async def main():
        room = make(places=2, waiting=9, expected=10)
        for _ in range(3):
            room.enter(start_within=5)
        with pytest.raises(StartTooLate, match="about 10 s"):
            room.enter(start_within=9)
        assert room.waiting == 1
        assert room.enter(start_within=10).position == 2

    run(main())


def test_a_turn_that_does_not_come_in_time_frees_the_place():
    async def main():
        room, now = make(places=1, waiting=9, expected=1), asyncio.get_running_loop().time
        started = now()
        room.enter()  # runs for ever
        hurried, patient = room.enter(start_within=3), room.enter()
        with pytest.raises(StartTooLate, match="in time"):
            async with hurried:
                raise AssertionError("must not run")
        assert now() - started == pytest.approx(3) and patient.position == 1

    run(main())


def test_the_average_follows_the_measured_durations():
    now = 0.0

    async def main():
        nonlocal now
        room = WaitingRoom(places=1, waiting=5, expected=10, clock=lambda: now)
        async with room.enter():
            now += 20
        assert room.average == pytest.approx(12)
        for _ in range(60):
            async with room.enter():
                now += 3
        assert room.average == pytest.approx(3, rel=1e-3)
        room.enter().leave()  # was never used, says nothing about durations
        assert room.average == pytest.approx(3, rel=1e-3)

    asyncio.run(main())


def test_leaving_in_every_state():
    async def main():
        room = make(places=1, waiting=9)
        running, first, second, third = (room.enter() for _ in range(4))

        async def use(place):
            async with place:
                return place.position

        waiting = asyncio.create_task(use(first))
        await asyncio.sleep(1)
        waiting.cancel()
        await asyncio.wait({waiting})
        assert waiting.cancelled() and second.position == 1
        second.leave()
        second.leave()
        assert third.position == 1
        with pytest.raises(LookupError):
            async with running:
                raise LookupError
        assert third.position == 0 and room.running == 1
        assert await use(third) == 0
        assert (room.running, room.waiting) == (0, 0)
        with pytest.raises(RuntimeError, match="one use"):
            await use(third)

    run(main())


def test_a_turn_that_comes_together_with_a_cancellation_is_passed_on():
    async def main():
        room = make(places=1, waiting=9)
        running, first, second = (room.enter() for _ in range(3))

        async def use(place):
            async with place:
                return "in"

        tasks = [asyncio.create_task(use(place)) for place in (first, second)]
        await asyncio.sleep(0)
        running.leave()  # the first one has the turn, but its task has not run yet
        tasks[0].cancel()
        assert await asyncio.wait_for(tasks[1], 1) == "in"
        assert tasks[0].cancelled() and room.running == 0

    run(main())


@pytest.mark.parametrize("seed", range(5))
def test_random_traffic_loses_no_place_and_keeps_the_limits(seed):
    async def main():
        pick, room = random.Random(seed), make(places=3, waiting=5)
        active = finished = 0

        async def visit():
            nonlocal active, finished
            await asyncio.sleep(pick.random() * 60)
            async with room.enter(start_within=pick.choice((None, 1, 5))):
                active += 1
                assert active <= 3 and room.running <= 3
                try:
                    await asyncio.sleep(pick.random() * 3)
                finally:
                    active -= 1
                finished += 1

        tasks = [asyncio.create_task(visit()) for _ in range(200)]
        for task in pick.sample(tasks, 50):
            await asyncio.sleep(pick.random())
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        kinds = {type(result) for result in results}
        assert kinds == {type(None), RoomFull, StartTooLate, asyncio.CancelledError}
        assert finished == results.count(None)
        assert (room.running, room.waiting, active) == (0, 0, 0)

    run(main())


def test_wrong_arguments():
    for wrong in (
        {"places": 0, "waiting": 1},
        {"places": 1, "waiting": -1},
        {"places": 1, "waiting": 1, "expected": 0},
    ):
        with pytest.raises(ValueError, match="must hold"):
            WaitingRoom(**wrong)
