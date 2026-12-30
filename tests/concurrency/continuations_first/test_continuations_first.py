import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.continuations_first import AdmissionGate, GateFull
from velopt.concurrency.continuations_first.benchmark import SUITE, make_jobs


def run(main):
    return run_virtual(main, strict=True)


async def settle():
    for _ in range(10):
        await asyncio.sleep(0)


@pytest.mark.parametrize("seed", range(6))
def test_a_job_that_is_in_is_never_refused_and_the_bounds_hold(seed):
    async def main():
        pick = random.Random(seed)
        gate = AdmissionGate(3, 10, new_every=pick.randint(1, 5))
        running, finished, refused = 0, 0, 0

        async def job():
            nonlocal running, finished, refused
            await asyncio.sleep(pick.uniform(0, 60))
            try:
                admission = gate.admit()
            except GateFull:
                refused += 1
                return
            with admission:
                for _ in range(pick.randint(1, 6)):
                    async with admission.step():
                        running += 1
                        assert running <= 3 and gate.jobs <= 10 and sum(gate.waiting) <= 10
                        await asyncio.sleep(pick.choice((0, 0.5, 3)))
                        running -= 1
                    await asyncio.sleep(pick.choice((0, 0, 1)))
                finished += 1

        await asyncio.gather(*(job() for _ in range(150)))
        assert finished + refused == 150 and refused > 0
        assert gate.jobs == 0 and gate.waiting == (0, 0) and gate._free == 3

    run(main())


def test_later_steps_go_first_and_new_jobs_get_their_share():
    async def main():
        gate = AdmissionGate(1, 100, new_every=3)
        order = []

        async def later(number):
            with gate.admit() as job:
                async with job.step():
                    pass
                await release.wait()
                async with job.step():
                    order.append(("later", number))

        async def first(number):
            with gate.admit() as job:
                async with job.step():
                    order.append(("first", number))

        release = asyncio.Event()
        tasks = [asyncio.create_task(later(n)) for n in range(6)]
        await settle()
        with gate.admit() as holder:
            async with holder.step():
                tasks += [asyncio.create_task(first(n)) for n in range(4)]
                await settle()
                release.set()
                await settle()
                assert gate.waiting == (4, 6)
        await asyncio.gather(*tasks)
        kinds = "".join(kind[0] for kind, _ in order)
        assert kinds == "llfllfllff"
        for kind in ("later", "first"):
            numbers = [number for what, number in order if what == kind]
            assert numbers == sorted(numbers)  # first come, first served

    run(main())


def test_new_jobs_are_not_starved_by_a_job_that_never_ends():
    async def main():
        gate = AdmissionGate(1, 5, new_every=4)
        begun = asyncio.Event()

        async def endless():
            with gate.admit() as job:
                while True:
                    async with job.step():
                        await asyncio.sleep(1)

        async def newcomer():
            with gate.admit() as job:
                async with job.step():
                    begun.set()

        greedy = [asyncio.create_task(endless()) for _ in range(3)]
        await asyncio.sleep(10)
        task = asyncio.create_task(newcomer())
        async with asyncio.timeout(6):
            await begun.wait()
        await task
        for other in greedy:
            other.cancel()
        await asyncio.wait(greedy)
        assert gate.jobs == 0 and gate._free == 1

    run(main())


def test_a_full_gate_refuses_at_once_and_leaving_makes_room():
    async def main():
        gate = AdmissionGate(1, 2)
        first, second = gate.admit(), gate.admit()
        with pytest.raises(GateFull, match="2 jobs"):
            gate.admit()
        async with first.step():
            assert gate.jobs == 2
        first.close()
        first.close()  # counted once
        assert gate.jobs == 1
        with gate.admit():
            assert gate.jobs == 2
        second.close()
        assert gate.jobs == 0

    run(main())


@pytest.mark.parametrize("granted", [False, True])
def test_a_cancelled_step_gives_its_place_back(granted):
    async def main():
        gate = AdmissionGate(1, 5)

        async def one():
            with gate.admit() as job:
                async with job.step():
                    pytest.fail("was cancelled before it got a slot")

        with gate.admit() as holder:
            step = holder.step()
            await step.__aenter__()
            waiting = asyncio.create_task(one())
            await settle()
            assert gate.waiting == (1, 0)
            if granted:
                await step.__aexit__(None, None, None)  # the slot goes to the task...
                waiting.cancel()  # ...which is cancelled before it runs again
            else:
                waiting.cancel()
                await settle()
                assert gate.waiting == (0, 0)
                await step.__aexit__(None, None, None)
            with pytest.raises(asyncio.CancelledError):
                await waiting
        assert gate._free == 1 and gate.jobs == 0 and gate.waiting == (0, 0)

    run(main())


def test_a_cancelled_first_step_is_still_a_first_step():
    async def main():
        gate = AdmissionGate(1, 5)
        with gate.admit() as holder, gate.admit() as job:
            async with holder.step():
                with pytest.raises(TimeoutError):
                    async with asyncio.timeout(1), job.step():
                        pytest.fail("no slot is free")
                step = job.step()
                task = asyncio.create_task(step.__aenter__())
                await settle()
                assert gate.waiting == (1, 0)
            await task
            assert gate._free == 0
            await step.__aexit__(None, None, None)
            assert gate._free == 1

    run(main())


def test_an_error_inside_of_a_step_frees_the_slot_and_the_place():
    async def main():
        gate = AdmissionGate(1, 1)
        for _ in range(3):
            with pytest.raises(OSError, match="broken"), gate.admit() as job:
                async with job.step():
                    raise OSError("broken")
        assert gate.jobs == 0 and gate._free == 1

    run(main())


def test_one_step_at_a_time_and_none_after_leaving():
    async def main():
        gate = AdmissionGate(2, 2)
        with gate.admit() as job:
            async with job.step():
                with pytest.raises(RuntimeError, match="one step"):
                    async with job.step():
                        pytest.fail("a second step at the same time")
            async with job.step():  # the refused one did not spoil anything
                pass
        with pytest.raises(RuntimeError, match="left"):
            async with job.step():
                pytest.fail("the job has left")
        assert gate._free == 2

    run(main())


@pytest.mark.parametrize("arguments", [(0, 1), (2, 1), (-1, 5)])
def test_wrong_arguments_are_refused(arguments):
    with pytest.raises(ValueError, match="slots"):
        AdmissionGate(*arguments)
    with pytest.raises(ValueError, match="new_every"):
        AdmissionGate(1, 1, new_every=0)


def test_only_one_queue_for_all_throws_work_away():
    jobs = make_jobs(300, seed=4)
    usual, gated = (variant.run(jobs) for variant in SUITE.variants)
    assert sum(usual.refused.values()) > 0
    assert sum(gated.refused.values()) == 0
    assert len(gated.finished) > len(usual.finished)
