import asyncio
import random
import threading

import pytest

from velopt.reliability.memory_admission import BudgetFull, MemoryBudget
from velopt.reliability.memory_admission.benchmark import SUITE


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 5))


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


def test_random_jobs_never_exceed_the_budget_and_leave_it_empty():
    pick = random.Random(1)

    async def main():
        budget = MemoryBudget(100)
        inside = []

        async def job(size, turns, fails):
            async with budget.reserve(size):
                inside.append(size)
                shares = [min(one, 100) for one in inside]
                assert sum(shares) <= budget.used <= 100  # some are admitted but not running yet
                for _ in range(turns):
                    await asyncio.sleep(0)
                inside.remove(size)
                if fails:
                    raise LookupError
            return size

        sizes = [pick.choice([0, 1, 5, 30, 60, 100, 170]) for _ in range(300)]
        tasks = [
            asyncio.create_task(job(size, pick.randrange(4), pick.random() < 0.2)) for size in sizes
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        assert all(
            r == s or isinstance(r, LookupError) for r, s in zip(results, sizes, strict=True)
        )
        assert (budget.used, budget.waiting, budget.peak) == (0, 0, 100)

    run(main())


def test_threads_never_exceed_the_budget_and_leave_it_empty():
    budget = MemoryBudget(50)
    guard, real, highest = threading.Lock(), [0], [0]
    pick = random.Random(2)
    plans = [[pick.randrange(1, 40) for _ in range(40)] for _ in range(8)]

    def work(plan):
        for size in plan:
            with budget.reserve(size):
                with guard:
                    real[0] += size
                    highest[0] = max(highest[0], real[0])
                with guard:
                    real[0] -= size

    threads = [threading.Thread(target=work, args=(plan,), daemon=True) for plan in plans]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert highest[0] <= 50 and budget.peak <= 50
    assert (budget.used, budget.waiting) == (0, 0)


def test_jobs_start_in_the_order_of_arrival_even_if_a_later_one_would_fit():
    async def main():
        budget, order = MemoryBudget(10), []

        async def job(name, size):
            async with budget.reserve(size):
                order.append(name)
                await asyncio.sleep(0)

        async with budget.reserve(5):
            tasks = [asyncio.create_task(job(n, s)) for n, s in (("large", 8), ("small", 1))]
            await settle()
            assert order == [] and budget.waiting == 2
        await asyncio.gather(*tasks)
        assert order == ["large", "small"]

    run(main())


def test_a_job_above_the_budget_runs_alone():
    async def main():
        budget, log = MemoryBudget(10), []

        async def job(name, size):
            async with budget.reserve(size):
                log.append(f"{name} in")
                await asyncio.sleep(0)
                log.append(f"{name} out")

        await asyncio.gather(job("a", 1), job("huge", 1000), job("b", 1))
        assert log == ["a in", "a out", "huge in", "huge out", "b in", "b out"]
        assert budget.peak == 10

    run(main())


def test_a_smaller_real_size_lets_the_next_job_in_before_the_first_ends():
    async def main():
        budget = MemoryBudget(10)
        entered = asyncio.Event()

        async def second():
            async with budget.reserve(6):
                entered.set()

        async with budget.reserve(9) as held:
            task = asyncio.create_task(second())
            await settle()
            assert not entered.is_set()
            held.resize(4)
            await entered.wait()
            assert held.amount == 4
        await task
        assert budget.used == 0

    run(main())


def test_a_larger_real_size_is_taken_if_free_and_refused_unchanged_if_not():
    budget = MemoryBudget(10)
    with budget.reserve(2) as first:
        first.resize(7)
        with budget.reserve(3) as second:
            with pytest.raises(BudgetFull, match="not free"):
                second.resize(4)
            assert (second.amount, budget.used) == (3, 10)
            with pytest.raises(BudgetFull):
                second.resize(500)
        first.resize(500)  # alone, so it may have everything
        assert budget.used == 10
    assert (budget.used, budget.peak) == (0, 10)


def test_refusal_by_time_and_by_the_length_of_the_queue():
    async def main():
        budget = MemoryBudget(10, max_waiting=1)
        async with budget.reserve(10):
            with pytest.raises(BudgetFull, match="now"):
                async with budget.reserve(1, timeout=0):
                    pytest.fail("there is no room")
            with pytest.raises(BudgetFull, match="within"):
                async with budget.reserve(1, timeout=0.01):
                    pytest.fail("there is no room")
            assert budget.waiting == 0
            waiter = asyncio.create_task(budget.reserve(1).__aenter__())
            await settle()
            with pytest.raises(BudgetFull, match="already waiting"):
                async with budget.reserve(1):
                    pytest.fail("the queue is full")
        (await waiter).release()
        assert (budget.used, budget.waiting) == (0, 0)

    run(main())
    budget = MemoryBudget(10)
    with (
        budget.reserve(10),
        pytest.raises(BudgetFull, match="within"),
        budget.reserve(1, timeout=0.01),
    ):
        pytest.fail("there is no room")
    assert (budget.used, budget.waiting) == (0, 0)


def test_a_waiter_that_gives_up_unblocks_those_behind_it():
    async def main():
        budget = MemoryBudget(10)
        async with budget.reserve(5):
            large = asyncio.create_task(budget.reserve(9).__aenter__())
            small = asyncio.create_task(budget.reserve(5).__aenter__())
            await settle()
            assert budget.waiting == 2
            large.cancel()
            (await small).release()
            with pytest.raises(asyncio.CancelledError):
                await large
        assert (budget.used, budget.waiting) == (0, 0)

    run(main())


@pytest.mark.parametrize("cancel_first", [True, False])
def test_a_cancel_in_the_moment_of_admission_loses_nothing(cancel_first):
    async def main():
        budget = MemoryBudget(10)
        first = await budget.reserve(10).__aenter__()

        async def job():
            async with budget.reserve(4):
                await asyncio.Event().wait()

        task = asyncio.create_task(job())
        await settle()
        steps = [task.cancel, first.release]
        for step in steps if cancel_first else reversed(steps):
            step()  # both happen before the waiting task runs again
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (budget.used, budget.waiting) == (0, 0)

    run(main())


def test_threads_and_an_event_loop_share_one_budget():
    async def main():
        budget = MemoryBudget(10)
        held, go = threading.Event(), threading.Event()

        def in_thread():
            with budget.reserve(8):
                held.set()
                assert go.wait(5)

        thread = threading.Thread(target=in_thread, daemon=True)
        thread.start()
        assert await asyncio.to_thread(held.wait, 5)
        waiter = asyncio.create_task(budget.reserve(8).__aenter__())
        await settle()
        assert not waiter.done()
        go.set()
        (await waiter).release()
        thread.join(5)
        assert not thread.is_alive() and budget.used == 0

    run(main())


def test_a_waiter_whose_loop_is_gone_does_not_keep_its_share():
    budget = MemoryBudget(10)
    holder = budget.reserve(10)
    holder.__enter__()
    loop = asyncio.new_event_loop()
    waiting = budget.reserve(5).__aenter__()
    task = loop.create_task(waiting)
    loop.run_until_complete(asyncio.sleep(0))
    assert budget.waiting == 1
    loop.close()  # without cancelling: the task can never run again
    holder.release()
    assert (budget.used, budget.waiting) == (0, 0)
    task._log_destroy_pending = False
    waiting.close()


def test_release_twice_and_use_twice():
    budget = MemoryBudget(10)
    held = budget.reserve(4)
    with held:
        held.release()
        held.release()
        assert budget.used == 0
        with pytest.raises(RuntimeError, match="held"):
            held.resize(1)
    assert budget.used == 0
    with pytest.raises(RuntimeError, match="once"), held:
        pytest.fail("a reservation is not reusable")


@pytest.mark.parametrize(
    "wrong",
    [
        lambda: MemoryBudget(0),
        lambda: MemoryBudget(1, max_waiting=-1),
        lambda: MemoryBudget(1).reserve(-1),
        lambda: MemoryBudget(1).reserve(1, timeout=-1),
        lambda: MemoryBudget(1).reserve(1).resize(-1),
    ],
)
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError):
        wrong()


def test_the_benchmark_shows_the_limit_on_jobs_exceeding_the_memory():
    load = SUITE.datasets["small"]()
    count, budget = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(count, budget)
    assert count.peak > load.limit >= budget.peak
