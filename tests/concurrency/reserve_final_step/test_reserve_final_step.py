import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.reserve_final_step import Allowance, BudgetSpent, BudgetWithReserve
from velopt.concurrency.reserve_final_step.benchmark import SUITE


def run(main):
    return run_virtual(main, strict=True)


def make(**options):
    return BudgetWithReserve(clock=asyncio.get_running_loop().time, **options)


class Recorder:
    """A closing step that notes what it was given."""

    def __init__(self, calls=0, seconds=0.0):
        self.calls, self.seconds, self.seen = calls, seconds, []

    async def __call__(self, allowance, cut_by):
        self.seen.append((allowance.calls_left, round(allowance.seconds_left, 3), cut_by))
        if self.calls:
            allowance.spend(self.calls)
        await asyncio.sleep(self.seconds)
        return "closed"


@pytest.mark.parametrize("seed", range(8))
def test_no_run_is_lost_and_no_limit_is_exceeded(seed):
    async def main():
        pick, now = random.Random(seed), asyncio.get_running_loop().time
        for _ in range(60):
            calls, seconds = pick.randint(2, 12), pick.uniform(4, 20)
            budget = make(calls=calls, seconds=seconds, reserve_seconds=2)
            questions = [pick.uniform(0, 4) for _ in range(pick.randint(0, 15))]
            made, notes = 0, []

            async def work(allowance, questions=questions, notes=notes):
                nonlocal made
                for number, pause in enumerate(questions):
                    allowance.spend()
                    made += 1
                    await asyncio.sleep(pause)
                    notes.append(number)

            async def close(allowance, cut_by):
                nonlocal made
                allowance.spend()
                made += 1
                await asyncio.sleep(1.5)
                return cut_by

            start = now()
            closed = await budget.run(work, close)
            assert closed.partial == (len(notes) < len(questions))
            assert made <= calls and now() - start <= seconds + 1e-6
            assert closed.value == closed.cut_by

    run(main())


def test_the_last_call_is_kept_for_closing():
    async def main():
        close, made = Recorder(calls=1), []

        async def work(allowance):
            while True:
                allowance.spend()
                made.append(allowance.calls_left)

        closed = await make(calls=5, seconds=10).run(work, close)
        assert (closed.value, closed.cut_by, closed.partial) == ("closed", "calls", True)
        assert made == [3, 2, 1, 0]  # the fifth is not shown
        assert close.seen == [(1, 10, "calls")]

    run(main())


def test_work_that_ends_by_itself_is_complete_and_closing_gets_all_the_rest():
    async def main():
        close = Recorder()

        async def work(allowance):
            allowance.spend(2)
            await asyncio.sleep(1)

        closed = await make(calls=8, seconds=10).run(work, close)
        assert not closed.partial and closed.cut_by is None
        assert close.seen == [(6, 9, None)]

    run(main())


def test_the_time_kept_back_is_left_for_closing():
    async def main():
        close, ended = Recorder(seconds=2.5), []

        async def work(allowance):
            try:
                await asyncio.sleep(100)
            finally:
                ended.append("cleaned up")

        closed = await make(calls=5, seconds=10, reserve_seconds=3).run(work, close)
        assert closed.cut_by == "time" and ended == ["cleaned up"]
        assert close.seen == [(5, 3, "time")]

    run(main())


@pytest.mark.parametrize(
    ("calls", "seconds", "share", "expected"),
    [(1, 8, 0.5, (0, 4)), (2, 20, 0.5, (1, 5)), (3, 4, 0.25, (0, 1)), (10, 100, 0.0, (0, 0))],
)
def test_the_reserve_is_never_more_than_its_share(calls, seconds, share, expected):
    budget = BudgetWithReserve(calls=calls, seconds=seconds, max_share=share)
    assert (budget.reserved_calls, budget.reserved_seconds) == expected


def test_nested_steps_see_the_reduced_budget_and_spend_from_it():
    async def main():
        async def work(allowance):
            assert (allowance.calls_left, allowance.seconds_left) == (9, 25)
            assert allowance.part().calls_left == 9
            part = allowance.part(calls=100, seconds=100)
            assert (part.calls_left, part.seconds_left) == (9, 25)
            small = part.part(calls=3, seconds=4)
            small.spend(2)
            assert [a.calls_left for a in (small, part, allowance)] == [1, 7, 7]
            with pytest.raises(BudgetSpent, match="calls"):
                small.spend(2)
            assert [a.calls_left for a in (small, part, allowance)] == [1, 7, 7]  # took none
            await asyncio.sleep(4)
            with pytest.raises(BudgetSpent, match="time"):
                small.spend()
            allowance.spend(7)
            assert (small.calls_left, part.calls_left) == (0, 0)

        closed = await make(calls=10, seconds=30).run(work, Recorder())
        assert not closed.partial  # only a part had run out, and the work dealt with it

    run(main())


def test_a_refusal_that_the_work_caught_still_makes_the_result_partial():
    async def main():
        async def work(allowance):
            nested = allowance.part(calls=50)
            try:
                nested.spend(20)
            except BudgetSpent:
                return

        assert (await make(calls=5, seconds=10).run(work, Recorder())).cut_by == "calls"

    run(main())


def test_the_limit_of_a_part_can_cut_the_work():
    async def main():
        async def work(allowance):
            part = allowance.part(seconds=1)
            await asyncio.sleep(1)
            part.spend()

        close = Recorder()
        assert (await make(calls=5, seconds=10).run(work, close)).cut_by == "time"
        assert close.seen == [(5, 9, "time")]

    run(main())


def test_a_group_of_tasks_that_runs_out_is_closed_too():
    async def main():
        async def one(allowance):
            for _ in range(5):
                allowance.spend()
                await asyncio.sleep(1)

        async def work(allowance):
            async with asyncio.TaskGroup() as group:
                for _ in range(3):
                    group.create_task(one(allowance))

        close = Recorder(calls=1)
        assert (await make(calls=8, seconds=60).run(work, close)).cut_by == "calls"
        assert close.seen[0][0] == 1

        async def mixed(allowance):
            raise ExceptionGroup("both", [BudgetSpent("calls"), OSError("away")])

        with pytest.raises(ExceptionGroup, match="both"):
            await make(calls=8, seconds=60).run(mixed, close)
        assert len(close.seen) == 1

    run(main())


def test_a_time_limit_of_a_call_that_ends_with_the_work_is_no_error():
    async def main():
        async def work(allowance):
            async with asyncio.timeout(allowance.seconds_left):
                await asyncio.sleep(100)

        assert (await make(calls=5, seconds=10).run(work, Recorder())).cut_by == "time"

        async def early(allowance):
            async with asyncio.timeout(1):
                await asyncio.sleep(100)

        with pytest.raises(TimeoutError):
            await make(calls=5, seconds=10).run(early, Recorder())

    run(main())


def test_work_that_ignores_its_cancellation_is_partial_all_the_same():
    async def main():
        async def work(allowance):
            try:
                await asyncio.sleep(100)
            except asyncio.CancelledError:
                await asyncio.sleep(1)  # uses the reserve

        close = Recorder()
        assert (await make(calls=5, seconds=10).run(work, close)).cut_by == "time"
        assert close.seen == [(5, 4, "time")]

    run(main())


def test_another_error_and_a_cancellation_are_passed_on_without_closing():
    async def main():
        close = Recorder()

        async def broken(allowance):
            raise OSError("away")

        with pytest.raises(OSError, match="away"):
            await make(calls=5, seconds=10).run(broken, close)

        task = asyncio.create_task(make(calls=5, seconds=10).run(lambda _: asyncio.sleep(9), close))
        await asyncio.sleep(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert close.seen == []

    run(main())


def test_closing_runs_once_even_if_it_fails_or_takes_too_long():
    async def main():
        async def nothing(allowance):
            await asyncio.sleep(0)

        seen = []

        async def fails(allowance, cut_by):
            seen.append(cut_by)
            raise TimeoutError("its own")

        with pytest.raises(TimeoutError, match="its own"):
            await make(calls=5, seconds=10).run(nothing, fails)
        assert seen == [None]
        slow = Recorder(seconds=11)
        with pytest.raises(BudgetSpent, match="time"):
            await make(calls=5, seconds=10).run(nothing, slow)
        greedy = Recorder(calls=6)
        with pytest.raises(BudgetSpent, match="calls"):
            await make(calls=5, seconds=10).run(nothing, greedy)
        assert len(slow.seen) == len(greedy.seen) == 1

    run(main())


def test_an_allowance_works_without_a_loop():
    now = [0.0]
    allowance = Allowance(2, 5.0, lambda: now[0])
    allowance.spend()
    now[0] = 5.0
    with pytest.raises(BudgetSpent) as caught:
        allowance.spend()
    assert caught.value.limit == allowance.ran_out == "time" and allowance.calls_left == 1
    assert allowance.seconds_left == 0


@pytest.mark.parametrize(
    "wrong",
    [
        {"calls": 0},
        {"seconds": 0},
        {"seconds": float("nan")},
        {"reserve_calls": -1},
        {"reserve_seconds": -1},
        {"max_share": 1.0},
        {"max_share": -0.1},
    ],
)
def test_wrong_arguments_are_refused(wrong):
    with pytest.raises(ValueError, match="must"):
        BudgetWithReserve(**{"calls": 5, "seconds": 10, **wrong})
    allowance = Allowance(2, 5.0, lambda: 0.0)
    for call in (lambda: allowance.spend(0), lambda: allowance.part(calls=-1)):
        with pytest.raises(ValueError, match="must"):
            call()


def test_only_the_reserve_brings_every_run_to_an_end():
    runs = SUITE.datasets["small"]()
    usual, kept = (variant.run(runs) for variant in SUITE.variants)
    assert usual.summaries.count(None) > 0 and usual.partial == 0
    assert kept.summaries.count(None) == 0 and kept.partial > 0
