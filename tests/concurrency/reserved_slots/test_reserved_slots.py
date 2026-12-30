import asyncio
import itertools
import random

import pytest

from velopt.concurrency.reserved_slots import PriorityLimiter
from velopt.concurrency.reserved_slots.baseline import OneLimit

URGENT, BACKGROUND = True, False


def run(main):
    async def guarded():
        await asyncio.wait_for(main, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(guarded())


async def turns(count=1):
    for _ in range(count):
        await asyncio.sleep(0)


async def take(limit, *classes):
    """Start one acquisition for each class, in order, and say which were served at once."""
    tasks = [asyncio.create_task(limit.acquire(urgent=urgent)) for urgent in classes]
    await turns()
    return tasks


def test_background_leaves_the_reserve_and_urgent_finds_it():
    async def main():
        limit = PriorityLimiter(4, urgent_reserved=1)
        tasks = await take(limit, *[BACKGROUND] * 6)
        assert [task.done() for task in tasks] == [True] * 3 + [False] * 3
        (urgent,) = await take(limit, URGENT)
        assert urgent.done()
        limit.release(urgent=True)  # free again, but not for background
        assert limit.waiting(urgent=False) == 3
        for held in (3, 3, 3, 2, 1, 0):
            limit.release(urgent=False)
            assert limit.held(urgent=False) == held
        await asyncio.gather(*tasks)

    run(main())


def test_urgent_may_use_every_slot_when_nobody_else_wants_them():
    async def main():
        limit = PriorityLimiter(3)
        assert all(task.done() for task in await take(limit, *[URGENT] * 3))
        assert limit.held(urgent=True) == 3

    run(main())


def test_a_freed_slot_goes_to_the_background_share_first_then_to_urgent_then_to_the_rest():
    async def main():
        limit = PriorityLimiter(3, urgent_reserved=1, background_reserved=1)
        await take(limit, *[URGENT] * 3)
        tasks = await take(limit, *[BACKGROUND] * 3, *[URGENT] * 2)
        names, order = ["b1", "b2", "b3", "u1", "u2"], []
        for released in (URGENT, URGENT, URGENT, URGENT, URGENT, BACKGROUND):
            limit.release(urgent=released)
            await turns()
            order.append([n for n, task in zip(names, tasks, strict=True) if task.done()])
        assert order[0] == ["b1"]
        assert order[1] == ["b1", "u1"]
        assert order[2] == ["b1", "u1", "u2"]
        assert order[3] == order[4] == ["b1", "b2", "u1", "u2"]  # b3 would take the reserve
        assert order[5] == names

    run(main())


def test_background_moves_on_during_endless_urgent_work():
    async def count(limit):
        done, stop = 0, False

        async def urgent():
            while not stop:
                async with limit.slot(urgent=True):
                    await turns()

        async def background():
            nonlocal done
            while not stop:
                async with limit.slot():
                    await turns()
                done += 1

        tasks = [asyncio.create_task(urgent()) for _ in range(6)]
        await turns(2)
        tasks += [asyncio.create_task(background()) for _ in range(2)]
        await turns(200)
        progress, stop = done, True
        await asyncio.gather(*tasks)
        return progress

    async def main():
        assert await count(PriorityLimiter(2, urgent_reserved=0, background_reserved=0)) == 0
        assert await count(PriorityLimiter(2)) >= 50

    run(main())


@pytest.mark.parametrize(
    ("slots", "reserves"), [(1, (0, 1)), (4, (1, 1)), (5, (2, 0)), (6, (2, 3))]
)
def test_the_rules_hold_under_random_load_with_cancellations(slots, reserves):
    async def main():
        urgent_reserved, background_reserved = reserves
        limit = PriorityLimiter(
            slots, urgent_reserved=urgent_reserved, background_reserved=background_reserved
        )
        pick, inside, began, now = random.Random(slots), [0, 0], ({}, {}), 0

        def check():
            urgent, background = limit.held(urgent=True), limit.held(urgent=False)
            assert 0 <= inside[True] <= urgent
            assert 0 <= inside[False] <= background <= slots - urgent_reserved
            assert urgent + background <= slots
            if urgent + background < slots:  # a slot is free: nobody waits who may have it
                living = [sum(not turn.done() for turn in line) for line in limit._lines]
                assert living[True] == 0
                assert living[False] == 0 or background == slots - urgent_reserved

        async def clock():
            nonlocal now
            while True:
                now += 1
                await turns()

        async def job(number, urgent):
            async with limit.slot(urgent=urgent):
                began[urgent][number] = now
                inside[urgent] += 1
                try:
                    for _ in range(pick.randrange(4)):
                        check()
                        await turns()
                finally:
                    inside[urgent] -= 1

        jobs, ticking = [], asyncio.create_task(clock())
        for number in range(800):
            jobs.append(asyncio.create_task(job(number, pick.random() < 0.5)))
            if pick.random() < 0.4:
                pick.choice(jobs).cancel()
            if pick.random() < 0.5:
                await turns()
            check()
        results = await asyncio.gather(*jobs, return_exceptions=True)
        assert {type(result) for result in results} == {type(None), asyncio.CancelledError}
        ticking.cancel()
        await asyncio.wait([ticking])
        for urgent in (URGENT, BACKGROUND):
            # First come, first served. A task that has waited needs one more turn to wake up.
            turn_of = [began[urgent][number] for number in sorted(began[urgent])]
            latest = list(itertools.accumulate(turn_of, max))
            assert all(late - turn <= 1 for late, turn in zip(latest, turn_of, strict=True))
            assert limit.held(urgent=urgent) == limit.waiting(urgent=urgent) == 0

    run(main())


@pytest.mark.parametrize("granted_first", [False, True])
@pytest.mark.parametrize("urgent", [False, True])
def test_a_cancellation_that_races_with_a_grant_passes_the_slot_on(urgent, granted_first):
    async def main():
        limit = PriorityLimiter(1, urgent_reserved=0)
        await limit.acquire(urgent=urgent)
        leaver, stayer = await take(limit, urgent, urgent)
        if granted_first:
            limit.release(urgent=urgent)
            leaver.cancel()
        else:
            leaver.cancel()
            limit.release(urgent=urgent)
        with pytest.raises(asyncio.CancelledError):
            await leaver
        await stayer
        assert limit.held(urgent=urgent) == 1
        limit.release(urgent=urgent)
        assert limit.held(urgent=urgent) == 0

    run(main())


def test_all_jobs_are_done_as_with_one_semaphore_and_errors_free_the_slot():
    async def main():
        async def job(limit, number):
            async with limit.slot(urgent=number % 3 == 0):
                await turns(number % 4)
                if number % 5 == 0:
                    raise LookupError(number)
                return number

        outcomes = []
        for limit in (OneLimit(3), PriorityLimiter(3)):
            jobs = (job(limit, number) for number in range(100))
            outcomes.append(await asyncio.gather(*jobs, return_exceptions=True))
        assert [str(result) for result in outcomes[0]] == [str(result) for result in outcomes[1]]
        assert limit.held(urgent=True) == limit.held(urgent=False) == 0

    run(main())


@pytest.mark.parametrize(
    ("slots", "urgent", "background"), [(1, 1, 0), (3, 2, 2), (3, -1, 1), (3, 1, -1), (0, 0, 0)]
)
def test_reserves_that_do_not_fit_are_refused(slots, urgent, background):
    with pytest.raises(ValueError, match="reserve"):
        PriorityLimiter(slots, urgent_reserved=urgent, background_reserved=background)


def test_releasing_the_wrong_class_is_refused():
    async def main():
        limit = PriorityLimiter(2)
        await limit.acquire(urgent=True)
        with pytest.raises(RuntimeError, match="more often"):
            limit.release(urgent=False)
        limit.release(urgent=True)

    run(main())
