import asyncio

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.early_start import baseline, start_early


def run(main):
    return run_virtual(main, strict=True)


async def load(value, seconds, log=None):
    try:
        await asyncio.sleep(seconds)
    except asyncio.CancelledError:
        await asyncio.sleep(0.5)
        if log is not None:
            log.append(value)
        raise
    if isinstance(value, Exception):
        raise value
    return value


def test_the_wait_is_the_longest_chain_and_not_the_sum():
    async def main(scope):
        started = asyncio.get_running_loop().time()
        async with scope() as inputs:
            first = inputs.start(load(1, 2))
            second = inputs.start(load(2, 5))
            third = inputs.start(load(await first + 10, 2))
            result = [await first, await second, await third]
        return result, asyncio.get_running_loop().time() - started

    early, usual = run(main(start_early)), run(main(baseline.one_after_another))
    assert early[0] == usual[0] == [1, 2, 11]
    assert early[1] == pytest.approx(5) and usual[1] == pytest.approx(9)


def test_an_optional_failure_drops_only_that_input():
    async def main():
        problem = OSError("no advert")
        async with start_early() as early:
            good = early.optional(load("news", 1), default="none")
            bad = early.optional(load(problem, 1), default="none")
            needed = early.start(load("user", 2))
            assert [await good, await bad, await needed] == ["news", "none", "user"]
            assert early.dropped == [problem]

    run(main())


def test_a_required_failure_appears_where_it_is_awaited_and_ends_the_others():
    async def main():
        ended, reached = [], []
        with pytest.raises(LookupError):
            async with start_early() as early:
                early.start(load("slow", 100, ended))
                early.optional(load("slow too", 100, ended), default=None)
                broken = early.start(load(LookupError("gone"), 1))
                await asyncio.sleep(2)
                reached.append("a line after the failure")
                await broken
        assert sorted(ended) == ["slow", "slow too"] and len(reached) == 1

    run(main())


def test_inputs_nobody_awaited_leave_no_task_and_no_noise():
    async def main():
        async with start_early() as early:
            early.start(load(ValueError("never asked for"), 1))
            early.start(load("never needed", 100))
            early.start(load("not even begun", 1))
            await asyncio.sleep(2)
        async with start_early() as early:
            early.start(load("cancelled before its first step", 1))
            early.optional(load("the same", 1), default=None)

    run(main())  # strict: a task left behind or an unseen error fails here


@pytest.mark.parametrize("times", [1, 2])
def test_a_cancelled_block_waits_for_its_inputs(times):
    async def main():
        ended = []

        async def work():
            async with start_early() as early:
                early.start(load("a", 100, ended))
                await early.optional(load("b", 100, ended), default=None)

        task = asyncio.create_task(work())
        for _ in range(times):
            await asyncio.sleep(0.2)
            task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sorted(ended) == ["a", "b"]

    run(main())


def test_an_optional_input_cut_off_by_the_end_gives_its_default():
    async def main():
        async with start_early() as early:
            late = early.optional(load("late", 100), default="default")
        assert await late == "default" and early.dropped == []

    run(main())


def test_nothing_starts_after_the_end():
    async def main():
        async with start_early() as early:
            assert await early.start(load("in time", 0)) == "in time"
        for start in (early.start, lambda work: early.optional(work, None)):
            with pytest.raises(RuntimeError, match="has ended"):
                start(load("too late", 0))

    run(main())
