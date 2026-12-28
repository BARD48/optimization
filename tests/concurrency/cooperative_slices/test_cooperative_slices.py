import asyncio
import random

import pytest

from velopt.concurrency.cooperative_slices import baseline, sliced


def run(main):
    return asyncio.run(asyncio.wait_for(main, 5))


class Clock:
    """A clock that moves only when work is done."""

    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


async def stretches(costs, budget):
    """Work through items of these costs; return how long each stretch between two pauses was."""
    clock, starts, done = Clock(), [0], False

    async def other():
        while not done:
            if clock.now != starts[-1]:
                starts.append(clock.now)
            await asyncio.sleep(0)

    watcher = asyncio.create_task(other())
    seen = []
    async for cost in sliced(costs, budget=budget, clock=clock):
        clock.now += cost
        seen.append(cost)
    done = True
    await watcher
    assert seen == list(costs)
    return [b - a for a, b in zip(starts, [*starts[1:], clock.now], strict=True)]


def test_equal_steps_give_equal_stretches():
    assert run(stretches([1] * 100, budget=10)) == [10] * 10


def test_a_stretch_is_never_longer_than_the_budget_and_one_item():
    for seed in range(20):
        costs = random.Random(seed).choices([0, 1, 2, 7, 40], k=300)
        lengths = run(stretches(costs, budget=10))
        assert sum(lengths) == sum(costs)
        assert max(lengths) < 10 + 40
        # Apart from the last one, a stretch ends only when the budget is used up.
        assert min(lengths[:-1]) >= 10


def test_a_budget_of_nothing_pauses_between_all_items():
    assert run(stretches([1] * 20, budget=0)) == [1] * 20


@pytest.mark.parametrize("make", [list, dict, lambda: [None], lambda: "text", lambda: iter("ab")])
def test_same_items_in_the_same_order(make):
    async def main():
        result = [item async for item in sliced(make(), budget=0)]
        assert result == await baseline.work_through(lambda item: item, make())

    run(main())


def test_the_input_is_read_one_item_at_a_time():
    async def main():
        read = []
        items = (read.append(number) or number for number in range(100))
        async for number in sliced(items):
            assert len(read) == number + 1
            if number == 10:
                break
        assert len(read) == 11

    run(main())


def test_a_cancelled_loop_stops_at_the_next_pause():
    async def main():
        clock, seen = Clock(), []

        async def work():
            async for number in sliced(range(1000), budget=10, clock=clock):
                clock.now += 1
                seen.append(number)

        task = asyncio.create_task(work())
        await asyncio.sleep(0)
        assert len(seen) == 10
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(seen) == 10

    run(main())


def test_an_error_in_the_items_or_in_the_body_is_raised_as_it_is():
    async def main():
        def broken():
            yield 1
            raise OSError("no more")

        with pytest.raises(OSError, match="no more"):
            async for _ in sliced(broken()):
                assert True
        with pytest.raises(LookupError):
            async for _ in sliced([1, 2]):
                raise LookupError

    run(main())


def test_a_negative_budget_is_refused_at_the_call():
    with pytest.raises(ValueError, match="negative"):
        sliced([], budget=-1)
