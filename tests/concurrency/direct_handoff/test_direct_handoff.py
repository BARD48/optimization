import asyncio
import random

import pytest

from velopt.concurrency.direct_handoff import HandoffSemaphore
from velopt.concurrency.direct_handoff.baseline import CountingSemaphore


def run(main):
    async def guarded():
        await asyncio.wait_for(main, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(guarded())


async def turns(count=1):
    for _ in range(count):
        await asyncio.sleep(0)


async def newcomer_overtakes(limit):
    """A slot is freed while one task waits; a newcomer asks before that task has run."""
    order = []

    async def take(name):
        async with limit:
            order.append(name)

    await limit.acquire()
    first = asyncio.create_task(take("first in line"))
    await turns()
    newcomer = asyncio.create_task(take("newcomer"))
    limit.release()
    # The newcomer is already scheduled, so it runs before the task that was woken only now.
    await asyncio.gather(first, newcomer)
    return order == ["newcomer", "first in line"]


def test_a_newcomer_cannot_overtake():
    async def main():
        assert await newcomer_overtakes(CountingSemaphore(1))
        assert not await newcomer_overtakes(HandoffSemaphore(1))

    run(main())


@pytest.mark.parametrize("slots", [1, 3])
def test_first_come_first_served_within_the_limit(slots):
    async def main():
        limit, order, held, most = HandoffSemaphore(slots), [], 0, 0
        pick = random.Random(slots)

        async def job(number):
            nonlocal held, most
            async with limit:
                order.append(number)
                held += 1
                most = max(most, held)
                assert held <= limit.held <= slots
                await turns(pick.randrange(4))
                held -= 1

        await asyncio.gather(*(job(number) for number in range(200)))
        assert order == list(range(200))
        assert most == slots
        assert (limit.held, limit.waiting) == (0, 0)

    run(main())


def test_a_slot_that_was_granted_counts_as_held_at_once():
    async def main():
        limit = HandoffSemaphore(1)
        await limit.acquire()
        waiting = asyncio.create_task(limit.acquire())
        await turns()
        assert (limit.held, limit.waiting) == (1, 1)
        limit.release()
        assert (limit.held, limit.waiting) == (1, 0)
        await waiting
        limit.release()
        assert limit.held == 0

    run(main())


@pytest.mark.parametrize("granted_first", [False, True])
def test_a_cancellation_that_races_with_a_grant_passes_the_slot_on(granted_first):
    async def main():
        limit = HandoffSemaphore(1)
        await limit.acquire()
        leaver, stayer = (asyncio.create_task(limit.acquire()) for _ in range(2))
        await turns()
        # Both in one turn of the loop: the leaver finds out about both at the same time.
        if granted_first:
            limit.release()
            leaver.cancel()
        else:
            leaver.cancel()
            limit.release()
        with pytest.raises(asyncio.CancelledError):
            await leaver
        await stayer
        assert (limit.held, limit.waiting) == (1, 0)
        limit.release()
        assert limit.held == 0

    run(main())


def test_random_cancellations_never_lose_or_double_a_slot():
    async def main():
        limit, pick, held, served = HandoffSemaphore(3), random.Random(7), 0, 0

        async def job():
            nonlocal held, served
            async with limit:
                held += 1
                assert held <= 3
                try:
                    await turns(pick.randrange(4))
                finally:
                    held -= 1
            served += 1

        jobs = [asyncio.create_task(job()) for _ in range(1500)]
        for task in pick.sample(jobs, 900):
            if pick.random() < 0.5:
                await turns()
            task.cancel()
        results = await asyncio.gather(*jobs, return_exceptions=True)
        assert {type(result) for result in results} == {type(None), asyncio.CancelledError}
        assert served == results.count(None) >= 600
        assert (held, limit.held, limit.waiting) == (0, 0, 0)
        for _ in range(3):  # all slots are still there
            await asyncio.wait_for(limit.acquire(), 1)

    run(main())


def test_an_error_inside_gives_the_slot_back():
    async def main():
        limit = HandoffSemaphore(1)
        for _ in range(3):
            with pytest.raises(LookupError):
                async with limit:
                    raise LookupError
        assert limit.held == 0

    run(main())


def test_a_timeout_in_line_leaves_no_trace():
    async def main():
        limit = HandoffSemaphore(1)
        async with limit:
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.01):
                    await limit.acquire()
            assert (limit.held, limit.waiting) == (1, 0)
        assert limit.held == 0

    run(main())


def test_wrong_use_is_refused():
    with pytest.raises(ValueError, match="at least 1"):
        HandoffSemaphore(0)
    limit = HandoffSemaphore(2)
    with pytest.raises(RuntimeError, match="more often"):
        limit.release()
