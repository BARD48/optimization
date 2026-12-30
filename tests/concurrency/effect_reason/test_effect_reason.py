import asyncio

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.effect_reason import CancelReason, JobCancelled, JobEnds
from velopt.concurrency.effect_reason.benchmark import SUITE, make_jobs

DEADLINE, SHUTDOWN = CancelReason.DEADLINE, CancelReason.SHUTDOWN


def run(main):
    return run_virtual(main, strict=True)


def counted(ends):
    assert ends.started == ends.running + sum(ends.counts.values())
    return {end: count for end, count in ends.counts.items() if count}


async def job(ends, seconds=100.0, *, timeout=None):
    async with ends.job(timeout=timeout):
        await asyncio.sleep(seconds)


async def outcome(task):
    """What the task ended with: ``None``, its error, or the class of a cancellation."""
    await asyncio.wait({task})
    return asyncio.CancelledError if task.cancelled() else task.exception()


@pytest.mark.parametrize("seed", range(5))
def test_every_end_is_counted_once_and_for_its_reason(seed):
    jobs = make_jobs(200, seed)
    result = SUITE.variants[1].run(jobs)
    assert sum(result.counted.values()) == len(jobs)
    assert {end: count for end, count in result.counted.items() if count} == result.truth


def test_done_and_failed():
    async def main():
        ends = JobEnds()
        await job(ends, 1)
        for error in (OSError("away"), TimeoutError("of a call inside")):
            with pytest.raises(type(error), match=str(error)):
                async with ends.job(timeout=5):
                    raise error
        assert counted(ends) == {"done": 1, "failed": 2}
        await asyncio.sleep(100)  # the timers are gone

    run(main())


def test_a_deadline_becomes_an_error_and_the_task_goes_on():
    async def main():
        ends = JobEnds()
        with pytest.raises(JobCancelled, match="deadline") as caught:
            await job(ends, timeout=3)
        assert caught.value.reason is DEADLINE
        assert asyncio.current_task().cancelling() == 0
        await asyncio.sleep(1)
        assert counted(ends) == {"cancelled by deadline": 1}

    run(main())


def test_a_caller_that_leaves_stays_a_cancellation():
    async def main():
        ends = JobEnds()
        task = asyncio.create_task(job(ends, timeout=50))
        await asyncio.sleep(1)
        assert ends.running == 1 and counted(ends) == {}
        task.cancel()
        assert await outcome(task) is asyncio.CancelledError
        with pytest.raises(TimeoutError):  # a time limit of the caller is the caller's
            async with asyncio.timeout(1):
                await job(ends, timeout=50)
        assert counted(ends) == {"cancelled by caller": 2}

    run(main())


def test_a_shutdown_stops_all_and_lets_nobody_in():
    async def main():
        ends = JobEnds()
        tasks = [asyncio.create_task(job(ends, seconds)) for seconds in (1, 90, 90)]
        await asyncio.sleep(2)
        assert ends.shutdown() == 2
        assert ends.shutdown() == 0  # they have been asked already
        assert [getattr(await outcome(task), "reason", None) for task in tasks] == [
            None,
            SHUTDOWN,
            SHUTDOWN,
        ]
        with pytest.raises(JobCancelled, match="shutdown"):
            await job(ends, 1)
        assert ends.started == 3 and ends.running == 0
        assert counted(ends) == {"done": 1, "cancelled by shutdown": 2}

    run(main())


@pytest.mark.parametrize("first", ["deadline", "shutdown"])
def test_the_first_of_two_reasons_counts(first):
    async def main():
        ends = JobEnds()

        async def slow_to_leave():
            async with ends.job(timeout=5 if first == "deadline" else 7):
                try:
                    await asyncio.sleep(100)
                finally:
                    await asyncio.sleep(3)

        task = asyncio.create_task(slow_to_leave())
        await asyncio.sleep(6)
        ends.shutdown()
        assert (await outcome(task)).reason.name.lower() == first
        assert counted(ends) == {f"cancelled by {first}": 1}

    run(main())


def test_a_caller_that_leaves_together_with_a_shutdown_is_still_cancelled():
    async def main():
        ends = JobEnds()
        task = asyncio.create_task(job(ends))
        await asyncio.sleep(1)
        ends.shutdown()
        task.cancel()
        assert await outcome(task) is asyncio.CancelledError
        assert counted(ends) == {"cancelled by shutdown": 1}

    run(main())


def test_what_happened_counts_and_not_what_was_asked():
    async def main():
        ends = JobEnds()

        async def finishes_anyway():
            async with ends.job(timeout=1):
                try:
                    await asyncio.sleep(100)
                except asyncio.CancelledError:
                    await asyncio.sleep(1)
            await asyncio.sleep(1)  # nothing of the cancellation is left
            return asyncio.current_task().cancelling()

        async def fails_in_its_cleanup():
            async with ends.job(timeout=1):
                try:
                    await asyncio.sleep(100)
                finally:
                    raise OSError("cannot save")

        assert await finishes_anyway() == 0
        with pytest.raises(OSError, match="cannot save"):
            await fails_in_its_cleanup()
        assert asyncio.current_task().cancelling() == 0
        assert counted(ends) == {"done": 1, "failed": 1}

    run(main())


def test_something_cancelled_inside_of_a_job_is_a_failure():
    async def main():
        ends = JobEnds()
        other = asyncio.get_running_loop().create_future()
        other.cancel()
        with pytest.raises(asyncio.CancelledError):
            async with ends.job():
                await other
        assert counted(ends) == {"failed": 1}

    run(main())


def test_nested_jobs_are_counted_each():
    async def main():
        ends = JobEnds()

        async def outer(inner_timeout):
            async with ends.job(timeout=5):
                with pytest.raises(JobCancelled):
                    await job(ends, timeout=inner_timeout)
                await asyncio.sleep(1)

        await outer(2)
        assert counted(ends) == {"done": 1, "cancelled by deadline": 1}
        task = asyncio.create_task(outer(None))
        await asyncio.sleep(1)
        ends.shutdown()
        assert (await outcome(task)).reason is SHUTDOWN
        assert counted(ends) == {
            "done": 1,
            "cancelled by deadline": 1,
            "cancelled by shutdown": 2,
        }

    run(main())


@pytest.mark.parametrize("waits", [False, True])
def test_a_job_may_shut_everything_down_itself(waits):
    async def main():
        ends = JobEnds()
        other = asyncio.create_task(job(ends))
        await asyncio.sleep(1)

        async def last():
            async with ends.job():
                ends.shutdown()
                if waits:
                    await asyncio.sleep(1)
            await asyncio.sleep(1)  # is not hit by a cancellation that was meant for the job
            return "went on"

        task = asyncio.create_task(last())
        end = await outcome(task)
        assert end.reason is SHUTDOWN if waits else task.result() == "went on"
        await outcome(other)
        expected = (
            {"cancelled by shutdown": 2} if waits else {"done": 1, "cancelled by shutdown": 1}
        )
        assert counted(ends) == expected

    run(main())


def test_a_wrong_timeout_is_refused_and_zero_is_none_left():
    async def main():
        ends = JobEnds()
        for wrong in (-1, float("nan")):
            with pytest.raises(ValueError, match="timeout"):
                await job(ends, timeout=wrong)
        assert ends.started == 0
        with pytest.raises(JobCancelled):
            await job(ends, timeout=0)
        assert counted(ends) == {"cancelled by deadline": 1}

    run(main())


def test_counters_here_and_there_do_not_add_up():
    jobs = SUITE.datasets["small"]()
    usual, once = (variant.run(jobs) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, once)
    assert once.wrong == 0 < usual.wrong
    assert sum(usual.counted.values()) > len(jobs)
