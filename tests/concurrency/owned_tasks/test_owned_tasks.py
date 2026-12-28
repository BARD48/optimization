import asyncio
import gc
import logging
import sys
import weakref

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.owned_tasks import OwnerClosed, TaskOwner, TasksStuck, TooManyTasks


def run(main):
    return run_virtual(main, strict=True)


async def forever():
    await asyncio.Event().wait()


async def fail(error):
    raise error


def test_a_task_nobody_holds_survives_the_garbage_collector():
    async def main():
        async with TaskOwner() as owner:
            # The task and the event it waits for hold only each other, and the owner the task.
            task = weakref.ref(owner.start(forever()))
            await asyncio.sleep(0)
            gc.collect()
            assert task() is not None and len(owner) == 1
        gc.collect()
        assert task() is None and len(owner) == 0

    run(main())


def test_each_failure_is_reported_once_and_harms_nobody():
    async def main():
        seen, done = [], []

        async def fine():
            await asyncio.sleep(1)
            done.append(1)

        def on_error(task, error):
            seen.append((task.get_name(), error))

        first, second = ValueError("a"), KeyError("b")
        async with TaskOwner(on_error=on_error) as owner:
            owner.start(fail(first), name="one")
            owner.start(fine())
            awaited = owner.start(fail(second), name="two")
            with pytest.raises(KeyError):
                await awaited
            await asyncio.sleep(2)
        assert seen == [("one", first), ("two", second)] and done == [1]

    run(main())


def test_without_a_callback_the_error_is_logged(caplog):
    async def main():
        async with TaskOwner() as owner:
            owner.start(fail(OSError("away")), name="index")
            await asyncio.sleep(0.1)

    with caplog.at_level(logging.ERROR):
        run(main())
    (record,) = caplog.records
    assert "index" in record.getMessage() and isinstance(record.exc_info[1], OSError)


def test_nothing_is_left_after_closing():
    async def main():
        cleaned, seen = [], []

        async def job(number):
            try:
                await forever()
            finally:
                await asyncio.sleep(number)
                cleaned.append(number)
                if number == 2:
                    raise RuntimeError("cleanup failed")

        async with TaskOwner(on_error=lambda _, error: seen.append(str(error))) as owner:
            tasks = [owner.start(job(number)) for number in range(4)]
            await asyncio.sleep(0)
        assert all(task.done() for task in tasks) and len(owner) == 0
        assert cleaned == [0, 1, 2, 3] and seen == ["cleanup failed"]
        with pytest.raises(OwnerClosed):
            owner.start(forever())
        await owner.aclose()

    run(main())


def test_an_error_in_the_body_passes_through_and_the_tasks_end():
    async def main():
        with pytest.raises(LookupError):
            async with TaskOwner() as owner:
                task = owner.start(forever())
                raise LookupError
        assert task.cancelled()

    run(main())


def test_the_number_of_tasks_is_bounded():
    async def main():
        async with TaskOwner(limit=2) as owner:
            first = owner.start(forever())
            owner.start(forever())
            with pytest.raises(TooManyTasks):
                owner.start(forever())
            first.cancel()
            await asyncio.wait({first})
            owner.start(forever())
            assert len(owner) == 2

    run(main())


def test_a_task_that_cannot_be_ended_is_named():
    async def main():
        release = asyncio.Event()

        async def deaf():
            while not release.is_set():
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    continue

        owner = TaskOwner(grace=2)
        task = owner.start(deaf(), name="deaf one")
        await asyncio.sleep(0)
        with pytest.raises(TasksStuck, match="deaf one") as caught:
            await owner.aclose()
        assert caught.value.tasks == [task]
        release.set()
        await owner.aclose()
        assert task.done()

    run(main())


@pytest.mark.parametrize("times", [1, 2])
def test_cancelling_the_close_does_not_leave_tasks(times):
    async def main():
        cleaned = []

        async def job():
            try:
                await forever()
            finally:
                await asyncio.sleep(1)
                cleaned.append(1)

        owner = TaskOwner()
        owner.start(job())
        await asyncio.sleep(0)
        closing = asyncio.create_task(owner.aclose())
        for _ in range(times):
            await asyncio.sleep(0.2)
            closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert cleaned == [1] and len(owner) == 0

    run(main())


def test_closing_twice_at_once_cancels_only_once():
    async def main():
        steps = []

        async def job():
            try:
                await forever()
            finally:
                await asyncio.sleep(1)
                steps.append("cleaned")

        owner = TaskOwner()
        owner.start(job())
        await asyncio.sleep(0)
        await asyncio.gather(owner.aclose(), owner.aclose())
        assert steps == ["cleaned"]

    run(main())


def test_a_task_cannot_close_its_owner():
    async def main():
        async with TaskOwner() as owner:
            with pytest.raises(RuntimeError, match="own owner"):
                await owner.start(owner.aclose())

    # the refusal is an error of that task, so it is also reported; here to the logger
    logging.disable(logging.CRITICAL)
    try:
        run(main())
    finally:
        logging.disable(logging.NOTSET)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_tasks_that_end_while_they_are_started():
    async def main():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        seen = []
        async with TaskOwner(limit=1, on_error=lambda _, error: seen.append(error)) as owner:
            owner.start(fail(ValueError("at once")))
        assert len(seen) == 1 and len(owner) == 0

    run(main())


def test_wrong_arguments():
    for wrong in ({"limit": 0}, {"grace": 0}):
        with pytest.raises(ValueError, match="limit must be"):
            TaskOwner(**wrong)
