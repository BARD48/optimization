import asyncio
import random
import threading

import pytest

from velopt.reliability.growing_reservations import (
    BudgetTimeout,
    GrowingBudget,
    JobTooLarge,
    benchmark,
)


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 5))


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


class Holder:
    """A job in a task of its own that does what it is told."""

    def __init__(self, budget):
        self.job = budget.job().__enter__()
        self.task = None

    async def ask(self, amount, **options):
        self.task = asyncio.create_task(self.job.agrow(amount, **options))
        await settle()
        return self.task.done()


def test_waiting_while_holding_deadlocks_and_this_budget_does_not():
    async def plain():
        free, changed = [100], asyncio.Condition()

        async def job():
            for _ in range(2):
                async with changed:
                    await changed.wait_for(lambda: free[0] >= 40)
                    free[0] -= 40
                await asyncio.sleep(0)

        await asyncio.wait_for(asyncio.gather(job(), job()), 0.05)

    with pytest.raises(TimeoutError):
        run(plain())

    async def grown():
        budget = GrowingBudget(100, job_limit=80)

        async def job():
            async with budget.job() as reservation:
                for _ in range(2):
                    await reservation.agrow(40)
                    await asyncio.sleep(0)

        await asyncio.gather(job(), job())
        assert (budget.used, budget.peak) == (0, 120)

    run(grown())


def test_only_the_oldest_holder_goes_over_the_budget():
    async def main():
        budget = GrowingBudget(100, job_limit=150)
        first, second = Holder(budget), Holder(budget)
        assert await first.ask(60) and await second.ask(40)
        assert not await second.ask(1)
        assert await first.ask(90)
        assert (budget.used, budget.waiting) == (190, 1)
        first.job.release()
        await settle()
        assert second.task.done() and budget.used == 41

    run(main())


def test_nobody_overtakes_the_queue_and_the_place_of_the_oldest_passes_on():
    async def main():
        budget = GrowingBudget(100, job_limit=100)
        oldest, next_oldest, large, small = (Holder(budget) for _ in range(4))
        assert await oldest.ask(50) and await next_oldest.ask(30)
        assert not await large.ask(90)
        assert not await small.ask(1)  # it would fit, but it came later
        assert not await next_oldest.ask(60)  # behind both in the queue
        oldest.job.release()
        await settle()
        # Its place falls to the second, which is served from the back of the queue.
        assert next_oldest.task.done() and next_oldest.job.held == 90
        assert not large.task.done() and not small.task.done()
        next_oldest.job.release()
        await settle()
        assert large.task.done() and small.task.done() and budget.used == 91

    run(main())


def test_a_request_larger_than_the_budget_is_served_when_nobody_holds():
    async def main():
        budget = GrowingBudget(10, job_limit=100)
        first, second = Holder(budget), Holder(budget)
        assert await first.ask(100) and not await second.ask(100)
        first.job.release()
        await settle()
        assert second.task.done() and budget.used == 100 and budget.peak == 100

    run(main())


@pytest.mark.parametrize("seed", range(25))
def test_random_schedules_always_move_and_stay_in_the_bound(seed):
    pick = random.Random(seed)
    budget = GrowingBudget(pick.randint(1, 60), job_limit=pick.randint(10, 40))

    def check():
        assert 0 <= budget.used <= budget.budget + budget.job_limit
        assert budget.used == sum(job.held for job in budget._holders)
        if budget.waiting:
            oldest = next(iter(budget._holders))  # somebody holds ...
            assert oldest._waiter is None  # ... and the oldest of them can move

    async def job():
        async with budget.job() as reservation:
            while reservation.held < budget.job_limit and pick.random() < 0.8:
                amount = pick.randint(0, budget.job_limit - reservation.held)
                before = reservation.held
                try:
                    await reservation.agrow(amount, timeout=pick.choice([None, None, 0]))
                except BudgetTimeout:
                    assert reservation.held == before
                check()
                await asyncio.sleep(0)
            if pick.random() < 0.1:
                raise LookupError

    async def main():
        tasks = [asyncio.create_task(job()) for _ in range(30)]
        while not all(task.done() for task in tasks):
            if pick.random() < 0.1:
                pick.choice(tasks).cancel()
            await asyncio.sleep(0)
            check()
        for task in tasks:
            assert task.cancelled() or isinstance(task.exception(), LookupError | None)
        assert (budget.used, budget.waiting, len(budget._holders)) == (0, 0, 0)

    run(main())


def test_random_jobs_in_threads_finish_and_stay_in_the_bound():
    budget = GrowingBudget(50, job_limit=40)
    failures = []

    def work(seed):
        pick = random.Random(seed)
        try:
            for _ in range(60):
                with budget.job() as job:
                    for _ in range(pick.randint(1, 4)):
                        job.grow(pick.randint(1, 10), timeout=5)
                        assert budget.used <= 90
        except BaseException as error:
            failures.append(error)

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not failures and not any(thread.is_alive() for thread in threads)
    assert (budget.used, budget.waiting) == (0, 0) and budget.peak <= 90


@pytest.mark.parametrize("held_before", [0, 5])
def test_a_grant_that_meets_a_cancellation_is_taken_back(held_before):
    async def main():
        budget = GrowingBudget(10, job_limit=10)
        first, second, third = (Holder(budget) for _ in range(3))
        assert await first.ask(10 - held_before)
        if held_before:
            assert await second.ask(held_before)
        assert not await second.ask(5) and not await third.ask(3)
        first.job.release()  # grants both ...
        assert second.job.held == held_before + 5
        second.task.cancel()  # ... before the second one has seen it
        await settle()
        assert second.task.cancelled() and second.job.held == held_before
        assert third.task.done() and budget.used == held_before + 3

    run(main())


def test_a_wait_that_is_cancelled_or_too_long_lets_the_next_one_in():
    async def main():
        budget = GrowingBudget(10, job_limit=20)
        first, large, small, late = (Holder(budget) for _ in range(4))
        assert await first.ask(5)
        assert not await large.ask(20) and not await small.ask(2)
        large.task.cancel()
        await settle()
        assert small.task.done() and budget.used == 7
        with pytest.raises(BudgetTimeout):
            await late.job.agrow(9, timeout=0.01)
        with pytest.raises(BudgetTimeout):
            await late.job.agrow(9, timeout=0)
        assert (late.job.held, budget.waiting) == (0, 0)

    run(main())


def test_threads_time_out_and_release_wakes_a_waiting_job():
    budget = GrowingBudget(10, job_limit=10)
    with budget.job() as first:
        first.grow(10)
        with budget.job() as second:
            with pytest.raises(BudgetTimeout):
                second.grow(1, timeout=0.01)
            seen = []

            def wait():
                try:
                    second.grow(1, timeout=5)
                except RuntimeError as error:
                    seen.append(str(error))

            thread = threading.Thread(target=wait, daemon=True)
            thread.start()
            for _ in range(5000):
                if budget.waiting:
                    break
                thread.join(0.001)
            with pytest.raises(RuntimeError, match="one request"):
                second.grow(1)
            second.release()
            thread.join(5)
            assert seen == ["the job was released while it waited"]
    assert (budget.used, budget.waiting) == (0, 0)


def test_a_waiter_whose_loop_is_closed_does_not_keep_its_share():
    budget = GrowingBudget(10, job_limit=10)
    holder = budget.job().__enter__()
    holder.grow(10)
    loop = asyncio.new_event_loop()
    lost = budget.job().__enter__()
    task = loop.create_task(lost.agrow(5))
    loop.run_until_complete(settle())
    task._log_destroy_pending = False
    loop.close()
    holder.release()
    assert (budget.used, budget.waiting) == (0, 0)


def test_limits_and_misuse():
    budget = GrowingBudget(10, job_limit=8)
    job = budget.job()
    with pytest.raises(RuntimeError, match="inside"):
        job.grow(1)
    with job:
        job.grow(0)
        assert not budget._holders
        job.grow(8)
        with pytest.raises(JobTooLarge):
            job.grow(1)
        with pytest.raises(ValueError):
            job.grow(-1)
        with pytest.raises(ValueError):
            job.grow(1, timeout=-1)
    job.release()
    with pytest.raises(RuntimeError, match="only once"), job:
        pass
    assert budget.used == 0
    with pytest.raises(ValueError):
        GrowingBudget(0, job_limit=1)


def test_the_benchmark_stays_within_the_same_memory():
    for name, sooner in (("small", True), ("large", False)):
        load = benchmark.SUITE.datasets[name]()
        worst, grown = (variant.run(load) for variant in benchmark.SUITE.variants)
        assert worst.results == grown.results
        assert max(worst.peak, grown.peak) <= load.memory
        assert (grown.turns < worst.turns) is sooner
