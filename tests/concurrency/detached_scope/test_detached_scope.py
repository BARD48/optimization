import asyncio
import logging
from contextvars import ContextVar

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.detached_scope import (
    DetachedOwner,
    DetachedRefused,
    DetachedTooLong,
    run_detached,
)

deadline = ContextVar("deadline", default=None)
request_id = ContextVar("request_id", default="none")
tenant = ContextVar("tenant")  # without a default


def run(main):
    return run_virtual(main, strict=True)


def seen():
    return deadline.get(), request_id.get(), tenant.get("unset")


def test_only_the_named_variables_come_along():
    async def main():
        async with DetachedOwner("index") as owner:

            async def work():
                before = seen()
                request_id.set("changed inside")
                return before

            deadline.set(5)
            request_id.set("r1")
            tenant.set("t1")
            assert await run_detached(work, owner=owner) == (None, "none", "unset")
            assert await run_detached(work, owner=owner, keep=[request_id]) == (None, "r1", "unset")
            assert await run_detached(work, owner=owner, keep=[tenant, deadline]) == (
                5,
                "none",
                "t1",
            )
            assert seen() == (5, "r1", "t1")

    run(main())


def test_a_named_variable_without_a_value_stays_without_one():
    async def main():
        async with DetachedOwner("index") as owner:

            async def work():
                return seen()

            assert await run_detached(work, owner=owner, keep=[tenant]) == (None, "none", "unset")

    run(main())


def test_the_work_is_called_in_its_own_context_as_well():
    async def main():
        async with DetachedOwner("index") as owner:
            request_id.set("r1")

            def work():  # reads the context before there is a coroutine
                value = request_id.get()
                return asyncio.sleep(0, value)

            assert await run_detached(work, owner=owner) == "none"

    run(main())


@pytest.mark.parametrize("how", ["returns", "fails", "is cancelled", "times out"])
def test_the_work_goes_on_however_the_request_ends(how):
    async def main():
        owner, done = DetachedOwner("index", seconds=100), []

        async def work():
            await asyncio.sleep(50)
            done.append(True)

        async def request():
            async with asyncio.timeout(1):
                run_detached(work, owner=owner)
                if how == "fails":
                    raise OSError
                if how != "returns":
                    await asyncio.Event().wait()

        task = asyncio.create_task(request())
        await asyncio.sleep(0.5)
        if how == "is cancelled":
            task.cancel()
        await asyncio.wait([task])
        assert task.cancelled() == (how == "is cancelled")
        if not task.cancelled():
            task.exception()
        assert len(owner) == 1 and not done
        assert await owner.aclose(finish=100) == 0
        assert done and owner.counts.done == 1 and owner.counts.seconds == pytest.approx(50)

    run(main())


def test_a_bounded_number_and_nothing_after_the_close():
    async def main():
        owner, called, go = DetachedOwner("mail", limit=2), [], asyncio.Event()

        async def work():
            called.append(True)
            await go.wait()

        tasks = [run_detached(work, owner=owner) for _ in range(2)]
        with pytest.raises(DetachedRefused, match="mail already has 2"):
            run_detached(work, owner=owner)
        go.set()
        await asyncio.gather(*tasks)
        await run_detached(work, owner=owner)
        assert await owner.aclose() == 0 == await owner.aclose()
        with pytest.raises(DetachedRefused, match="mail is closed"):
            run_detached(work, owner=owner)
        assert len(called) == 3 and owner.counts.started == 3 and owner.counts.refused == 2

    run(main())


def test_its_own_time_limit():
    async def main():
        told = []
        owner = DetachedOwner("index", seconds=10, on_error=lambda *what: told.append(what))

        async def forever():
            await asyncio.Event().wait()

        async def own_timeout():
            raise TimeoutError("of a call inside")

        long = run_detached(forever, owner=owner, name="page 3")
        short = run_detached(forever, owner=owner, seconds=1)
        inner = run_detached(own_timeout, owner=owner)
        began = asyncio.get_running_loop().time()
        with pytest.raises(DetachedTooLong, match="over 1 s"):
            await short
        assert asyncio.get_running_loop().time() - began == pytest.approx(1)
        with pytest.raises(DetachedTooLong, match="page 3"):
            await long
        with pytest.raises(TimeoutError, match="of a call inside"):
            await inner
        assert owner.counts.too_long == 2 and owner.counts.failed == 1
        assert [name for name, _ in told] == ["index: work", "index: work", "index: page 3"]
        await owner.aclose()

    run(main())


def test_errors_are_reported_once_and_logged_by_default(caplog):
    async def main():
        async with DetachedOwner("mail") as owner:

            async def work():
                raise OSError("no route")

            run_detached(work, owner=owner, name="to 7")
            await asyncio.sleep(1)
            assert owner.counts.failed == 1 and len(owner) == 0

    with caplog.at_level(logging.ERROR):
        run(main())
    assert [record.getMessage() for record in caplog.records] == ["detached work mail: to 7 failed"]


def test_closing_waits_then_cancels_and_accounts_for_everything():
    async def main():
        owner, cleaned = DetachedOwner("index"), []

        async def work(seconds):
            try:
                await asyncio.sleep(seconds)
            except asyncio.CancelledError:
                await asyncio.sleep(0.5)
                cleaned.append(seconds)
                raise

        for seconds in (1, 3, 20, 30):
            run_detached(lambda seconds=seconds: work(seconds), owner=owner)
        assert await owner.aclose(finish=5) == 2
        assert sorted(cleaned) == [20, 30] and len(owner) == 0
        counts = owner.counts
        assert (counts.started, counts.done, counts.cancelled) == (4, 2, 2)
        assert counts.seconds == pytest.approx(1 + 3 + 5.5 + 5.5)

    run(main())


def test_work_that_never_began_is_cancelled_without_being_called():
    async def main():
        owner, called = DetachedOwner("index"), []

        async def work():
            called.append(True)

        run_detached(work, owner=owner)
        assert await owner.aclose() == 1
        assert not called and owner.counts.cancelled == 1

    run(main())


def test_cancelling_the_close_cancels_the_work():
    async def main():
        owner = DetachedOwner("index")

        async def work():
            await asyncio.Event().wait()

        task = run_detached(work, owner=owner)
        closing = asyncio.create_task(owner.aclose(finish=1000))
        await asyncio.sleep(1)
        closing.cancel()
        await asyncio.wait([closing, task])
        assert closing.cancelled() and task.cancelled() and len(owner) == 0

    run(main())


def test_work_that_ignores_its_cancellation_is_named():
    async def main():
        owner, enough = DetachedOwner("index"), asyncio.Event()

        async def stubborn():
            while not enough.is_set():
                try:
                    await enough.wait()
                except asyncio.CancelledError:
                    continue

        task = run_detached(stubborn, owner=owner, name="page 9")
        await asyncio.sleep(0)
        with pytest.raises(TimeoutError, match="index: page 9"):
            await owner.aclose(grace=2)
        enough.set()
        await task

        async def closes_itself():
            await second.aclose()

        second = DetachedOwner("mail")
        with pytest.raises(RuntimeError, match="its own owner"):
            await run_detached(closes_itself, owner=second)
        await second.aclose()

    run(main())


@pytest.mark.parametrize("wrong", [{"name": ""}, {"limit": 0}, {"seconds": 0}])
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError):
        DetachedOwner(**{"name": "index", **wrong})

    async def main():
        owner = DetachedOwner("index")
        with pytest.raises(ValueError, match="seconds"):
            run_detached(lambda: asyncio.sleep(0), owner=owner, seconds=-1)
        with pytest.raises(ValueError, match="finish"):
            await owner.aclose(finish=-1)

    run(main())
