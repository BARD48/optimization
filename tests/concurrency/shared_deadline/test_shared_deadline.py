import asyncio
import math
import pickle
import random

import pytest

from velopt.concurrency.shared_deadline import Deadline, DeadlineExceeded
from velopt.concurrency.shared_deadline.benchmark import PATIENCE, STEP_TIMEOUT, Simulation


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def run(main):
    return asyncio.run(asyncio.wait_for(main, 5))


def test_the_time_runs_down_and_stops_at_nothing():
    clock = Clock()
    deadline = Deadline.after(10, clock=clock)
    for passed, left in ((0, 10), (4, 6), (9.5, 0.5), (10, 0), (500, 0)):
        clock.now = 1000 + passed
        assert deadline.remaining == left
        assert deadline.expired == (left == 0)


def test_a_step_gets_the_least_of_its_own_time_and_what_is_left_after_the_reserve():
    clock = Clock()
    deadline = Deadline.after(10, clock=clock)
    assert deadline.timeout() == 10
    assert deadline.timeout(3) == 3
    assert deadline.timeout(30) == 10
    assert deadline.timeout(30, reserve=4) == 6
    assert deadline.timeout(3, reserve=4) == 3
    clock.now += 8
    assert deadline.timeout(3) == 2
    assert deadline.timeout(3, reserve=0.5) == 1.5


def test_a_step_without_time_is_refused():
    clock = Clock()
    deadline = Deadline.after(5, clock=clock)
    with pytest.raises(DeadlineExceeded, match="no time"):
        deadline.timeout(reserve=5)
    with pytest.raises(DeadlineExceeded):
        deadline.timeout(0)
    clock.now += 5
    with pytest.raises(TimeoutError):  # it is one, so code that expects a timeout still works
        deadline.timeout(3)
    with pytest.raises(DeadlineExceeded):
        Deadline.after(0, clock=clock).timeout()


def test_a_child_never_ends_after_its_parent_however_deep():
    pick, clock = random.Random(1), Clock()
    for _ in range(200):
        chain = [Deadline.after(pick.uniform(0, 10), clock=clock)]
        for _ in range(6):
            clock.now += pick.choice([0, 0.3])
            chain.append(chain[-1].child(pick.uniform(0, 10), reserve=pick.choice([0, 0, 1])))
        left = [deadline.remaining for deadline in chain]
        assert left == sorted(left, reverse=True)
        clock.now += pick.uniform(0, 5)
        left = [deadline.remaining for deadline in chain]
        assert left == sorted(left, reverse=True)


def test_all_steps_together_stay_within_the_deadline():
    pick = random.Random(2)
    for _ in range(500):
        simulation = Simulation([pick.uniform(0, 0.7) for _ in range(6)])
        deadline = Deadline.after(PATIENCE, clock=simulation.clock)
        try:
            for step in simulation.steps:
                step(deadline.timeout(STEP_TIMEOUT))
        except TimeoutError:
            assert simulation.now > 0
        assert simulation.now <= PATIENCE + 1e-9
        assert simulation.late_steps == 0


def test_never_is_a_deadline_too():
    forever = Deadline.after(math.inf)
    assert forever.remaining == math.inf and not forever.expired
    assert forever.child().timeout() == math.inf
    assert 0 < forever.timeout(3) <= 3
    assert run(forever.run(lambda: asyncio.sleep(0, "done"))) == "done"


def test_work_that_is_in_time_returns_its_result_and_its_own_errors():
    async def main():
        deadline = Deadline.after(60)

        async def broken(error):
            raise error

        assert await deadline.run(lambda: asyncio.sleep(0, 7)) == 7
        with pytest.raises(LookupError):
            await deadline.run(lambda: broken(LookupError()))
        with pytest.raises(TimeoutError) as caught:
            await deadline.run(lambda: broken(TimeoutError("a step's own")))
        assert type(caught.value) is TimeoutError  # not ours: the deadline has not passed

    run(main())


def test_work_is_cancelled_at_the_deadline_and_cleans_up():
    async def main():
        cleaned = []

        async def work():
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.append(True)

        with pytest.raises(DeadlineExceeded, match="during this step"):
            await Deadline.after(0.01).run(work)
        assert cleaned == [True]
        assert not asyncio.current_task().cancelling()

    run(main())


def test_work_is_not_begun_after_the_deadline():
    clock, begun = Clock(), []
    deadline = Deadline.after(1, clock=clock)
    clock.now += 1
    with pytest.raises(DeadlineExceeded, match="no time"):
        run(deadline.run(lambda: begun.append(True)))
    assert begun == []


def test_the_inner_of_two_deadlines_does_not_claim_the_outer_one():
    async def main():
        outer = Deadline.after(60)

        async def step():
            return await outer.child(0.01).run(lambda: asyncio.Event().wait())

        with pytest.raises(DeadlineExceeded):
            await outer.run(step)
        assert outer.remaining > 50  # time for something else

    run(main())


def test_cancelling_from_outside_stays_a_cancellation():
    async def main():
        task = asyncio.create_task(Deadline.after(60).run(lambda: asyncio.Event().wait()))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(main())


def test_it_crosses_a_process_border_as_a_duration():
    here = Clock(now=5_000_000.0)  # the other side's clock has nothing to do with this one
    deadline = Deadline.after(30, clock=here)
    here.now += 10
    there = pickle.loads(pickle.dumps(deadline))
    assert 19 < there.remaining <= 20
    other = Clock(now=3.0)
    assert Deadline.after(float(f"{deadline.remaining:.3f}"), clock=other).remaining == 20


@pytest.mark.parametrize("wrong", [-1, math.nan])
def test_wrong_durations_are_refused(wrong):
    deadline = Deadline.after(1)
    with pytest.raises(ValueError, match="seconds must be"):
        Deadline.after(wrong)
    with pytest.raises(ValueError, match="own must be"):
        deadline.child(wrong)
    with pytest.raises(ValueError, match="reserve must be"):
        deadline.timeout(reserve=wrong)
    with pytest.raises(ValueError, match="must be a number"):
        Deadline(math.nan)
