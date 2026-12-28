import asyncio
import itertools
import logging
import random
import sys

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.latest_only import LatestOnly, baseline


def run(main):
    return run_virtual(main, strict=True)


async def deaf(value, seconds):
    """Goes on to its end whatever happens, and returns its value although it was cancelled."""
    loop = asyncio.get_running_loop()
    end = loop.time() + seconds
    while (left := end - loop.time()) > 0:
        try:
            await asyncio.sleep(left)
        except asyncio.CancelledError:
            continue
    if isinstance(value, Exception):
        raise value
    return value


async def polite(value, seconds):
    await asyncio.sleep(seconds)
    return value


@pytest.mark.parametrize("seconds", list(itertools.permutations((1, 2, 3, 4))))
def test_whatever_the_order_of_the_ends_only_the_newest_is_published(seconds):
    async def main():
        shown = []
        async with LatestOnly(shown.append) as latest:
            numbers = [latest.submit(deaf, at, wait) for at, wait in enumerate(seconds)]
            assert numbers == [1, 2, 3, 4]
            await asyncio.sleep(10)
        return shown

    assert run(main()) == [3]


def test_the_usual_way_can_end_with_an_old_answer():
    async def main():
        shown = []
        async with baseline.RunAll(shown.append) as every:
            every.submit(polite, "old", 2)
            every.submit(polite, "new", 1)
        return shown

    assert run(main()) == ["new", "old"]


def test_the_request_before_is_cancelled():
    async def main():
        shown, ended = [], []

        async def work(value):
            try:
                await asyncio.sleep(1)
            finally:
                ended.append((value, asyncio.current_task().cancelling()))
            return value

        async with LatestOnly(shown.append) as latest:
            latest.submit(work, "a")
            await asyncio.sleep(0.5)
            latest.submit(work, "b")
            latest.submit(work, "c")  # "b" is replaced before it begins
            await latest.settled()
        assert shown == ["c"] and ended == [("a", 1), ("c", 0)]

    run(main())


def test_results_that_are_not_overtaken_are_all_published():
    async def main():
        shown = []
        async with LatestOnly(shown.append) as latest:
            for number in range(5):
                latest.submit(polite, number, 1)
                await latest.settled()
        assert shown == [0, 1, 2, 3, 4]

    run(main())


def test_errors_of_the_newest_are_reported_and_older_ones_dropped():
    async def main():
        shown, errors = [], []
        async with LatestOnly(shown.append, on_error=errors.append) as latest:
            old, new = ValueError("old"), ValueError("new")
            latest.submit(deaf, old, 1)
            latest.submit(deaf, new, 2)
            await asyncio.sleep(3)
            assert errors == [new] and shown == []
            latest.submit(polite, "works again", 1)
            await latest.settled()
        assert shown == ["works again"]

    run(main())


def test_an_error_in_publish_is_an_error_too(caplog):
    async def main():
        def publish(value):
            raise RuntimeError(f"cannot show {value}")

        async with LatestOnly(publish) as latest:
            latest.submit(polite, 1, 1)
            await latest.settled()

    with caplog.at_level(logging.ERROR):
        run(main())
    assert "cannot show 1" in str(caplog.records[0].exc_info[1])


def test_settled_waits_for_a_request_that_came_later():
    async def main():
        shown = []
        async with LatestOnly(shown.append) as latest:
            await latest.settled()
            latest.submit(polite, 1, 5)
            waiting = asyncio.create_task(latest.settled())
            await asyncio.sleep(1)
            latest.submit(polite, 2, 5)
            await waiting
            assert shown == [2]

    run(main())


def test_closing_publishes_nothing_and_waits_even_when_cancelled():
    async def main():
        shown = []
        latest = LatestOnly(shown.append)
        latest.submit(deaf, "old", 4)
        latest.submit(deaf, "newest", 2)
        await asyncio.sleep(1)
        closing = asyncio.create_task(latest.aclose())
        await asyncio.sleep(0.5)
        closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert shown == [] and not latest._running
        with pytest.raises(RuntimeError, match="closed"):
            latest.submit(polite, 1, 1)
        await latest.aclose()

    run(main())


@pytest.mark.parametrize("seed", range(4))
def test_random_traffic_always_ends_with_the_newest(seed):
    async def main():
        pick, shown = random.Random(seed), []
        async with LatestOnly(shown.append) as latest:
            for number in range(100):
                latest.submit(pick.choice((deaf, polite)), number, pick.random() * 3)
                await asyncio.sleep(pick.random())
            await latest.settled()
            await asyncio.sleep(5)
        assert shown == sorted(shown) and shown[-1] == 99

    run(main())


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_requests_that_end_while_they_are_submitted():
    async def main():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        shown = []
        async with LatestOnly(shown.append) as latest:
            for number in range(3):
                latest.submit(polite, number, 0)
                await latest.settled()
        assert shown == [0, 1, 2]

    run(main())
