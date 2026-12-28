import asyncio

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.cancel_once import baseline, stop_task


def run(main):
    return run_virtual(main, strict=True)


async def cleaning(log, steps=5):
    try:
        await asyncio.Event().wait()
    finally:
        for step in range(steps):
            await asyncio.sleep(0.1)
            log.append(step)


async def stubborn(release):
    while not release.is_set():
        try:
            await release.wait()
        except asyncio.CancelledError:
            continue
    raise LookupError("failed long after it was given up on")


def test_the_cleanup_runs_to_its_end():
    async def main(stop):
        log = []
        task = asyncio.create_task(cleaning(log))
        await asyncio.sleep(0)
        return await stop(task), log

    result, log = run(main(stop_task))
    assert (result.ended, result.cancels, result.error) == (True, 1, None)
    assert log == [0, 1, 2, 3, 4]
    # the same task under the usual loop: ended as well, but its cleanup was broken off
    result, log = run(main(baseline.stop_task))
    assert result.ended and result.cancels > 1 and len(log) < 5


def test_a_stubborn_task_is_reported_and_its_late_error_is_not_lost_noise():
    async def main():
        release = asyncio.Event()
        task = asyncio.create_task(stubborn(release))
        await asyncio.sleep(0)
        started = asyncio.get_running_loop().time()
        result = await stop_task(task, grace=3, rounds=2)
        waited = asyncio.get_running_loop().time() - started
        assert (result.ended, result.cancels) == (False, 2)
        assert waited == pytest.approx(6)
        release.set()
        await asyncio.wait({task})
        del task

    run(main())


def test_a_second_request_reaches_a_task_that_swallowed_the_first():
    async def main():
        async def deaf_once():
            try:
                await asyncio.sleep(1000)
            except asyncio.CancelledError:
                await asyncio.sleep(1000)

        task = asyncio.create_task(deaf_once())
        await asyncio.sleep(0)
        result = await stop_task(task, grace=1, rounds=3)
        assert (result.ended, result.cancels, task.cancelled()) == (True, 2, True)

    run(main())


@pytest.mark.parametrize("times", [1, 3])
def test_our_own_cancellation_waits_for_the_cleanup(times):
    async def main():
        log = []
        task = asyncio.create_task(cleaning(log))
        await asyncio.sleep(0)
        caller = asyncio.create_task(stop_task(task))
        for _ in range(times):
            await asyncio.sleep(0.11)
            caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert task.done() and log == [0, 1, 2, 3, 4]

    run(main())


def test_a_timeout_around_it_still_becomes_a_timeout():
    async def main():
        log = []
        task = asyncio.create_task(cleaning(log))
        await asyncio.sleep(0)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await stop_task(task)
        assert log == [0, 1, 2, 3, 4]

    run(main())


def test_a_cancelled_caller_learns_of_a_task_that_still_runs():
    async def main():
        release = asyncio.Event()
        task = asyncio.create_task(stubborn(release), name="deaf")
        await asyncio.sleep(0)
        caller = asyncio.create_task(stop_task(task, grace=1, rounds=1))
        await asyncio.sleep(0.5)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError) as caught:
            await caller
        assert "deaf still runs after 1" in caught.value.__notes__[0]
        release.set()
        await asyncio.wait({task})

    run(main())


def test_errors_are_returned_not_raised():
    async def main():
        async def bad_cleanup():
            try:
                await asyncio.sleep(1000)
            finally:
                raise OSError("disk full")

        async def already_failed():
            raise KeyError("early")

        cleaning_up = asyncio.create_task(bad_cleanup())
        failed = asyncio.create_task(already_failed())
        finished = asyncio.create_task(asyncio.sleep(0, "value"))
        await asyncio.sleep(0.1)
        result = await stop_task(cleaning_up)
        assert isinstance(result.error, OSError) and result.cancels == 1
        result = await stop_task(failed)
        assert isinstance(result.error, KeyError) and result.cancels == 0
        result = await stop_task(finished)
        assert (result.ended, result.cancels, result.error) == (True, 0, None)

    run(main())


def test_a_task_that_never_started_ends_too():
    async def main():
        log = []
        result = await stop_task(asyncio.create_task(cleaning(log)))
        assert result.ended and log == []

    run(main())


def test_a_task_somebody_else_is_cancelling_is_not_disturbed():
    async def main():
        log = []
        task = asyncio.create_task(cleaning(log))
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.sleep(0.15)
        result = await stop_task(task)
        assert result.cancels == 0 and log == [0, 1, 2, 3, 4]
        again = await asyncio.gather(stop_task(task), stop_task(task))
        assert all(one.ended for one in again)

    run(main())


def test_wrong_arguments():
    async def main():
        with pytest.raises(ValueError, match="itself"):
            await stop_task(asyncio.current_task())
        task = asyncio.create_task(asyncio.sleep(0))
        for wrong in ({"grace": 0}, {"grace": -1}, {"rounds": 0}):
            with pytest.raises(ValueError, match="grace must be"):
                await stop_task(task, **wrong)
        await task

    run(main())
