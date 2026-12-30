import asyncio
import logging
import random
import sys

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.self_disabling_extra import OptionalExtra


def run(main):
    return run_virtual(main, strict=True)


def after(seconds, value):
    async def call():
        await asyncio.sleep(seconds)
        if isinstance(value, Exception):
            raise value
        return value

    return call


def deaf(seconds, value):
    """Ignores its cancellation."""

    async def call():
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        while (left := end - loop.time()) > 0:
            try:
                await asyncio.sleep(left)
            except asyncio.CancelledError:
                continue
        return value

    return call


def new(**options):
    return OptionalExtra(clock=asyncio.get_running_loop().time, **{"fast": 1, **options})


async def main_call(extras, seconds, target="t", value="final"):
    return await extras.view(target, lambda _: None).finish(after(seconds, value))


def test_nothing_extra_before_a_fast_main_call_was_seen():
    async def main():
        extras, shown = new(), []
        for expected in (["final"], ["extra", "final"]):
            view = extras.view("t", shown.append)
            assert view.offer(after(0.1, "extra")) == (len(expected) == 2)
            assert await view.finish(after(0.5, "final")) == "final"
            assert shown == expected
            shown.clear()
            await asyncio.sleep(0)

    run(main())


def test_off_after_a_slow_one_and_tried_again_later():
    async def main():
        extras = new(again_after=60)
        await main_call(extras, 1)
        assert extras.allowed("t")
        await main_call(extras, 1.1)
        assert not extras.allowed("t")
        await main_call(extras, 0.5)
        await asyncio.sleep(58)
        assert not extras.allowed("t")  # fast again, but the rest is not over
        await asyncio.sleep(2)
        assert extras.allowed("t")
        await main_call(extras, 9)
        await asyncio.sleep(1000)
        assert not extras.allowed("t")  # the last main call was slow; the next one decides
        await main_call(extras, 0.5)
        assert extras.allowed("t")

    run(main())


def test_targets_do_not_disturb_each_other_and_are_bounded():
    async def main():
        extras = new(max_targets=3)
        for target in "ab":
            await main_call(extras, 0.1, target)
        await main_call(extras, 5, "a")
        assert [extras.allowed(target) for target in "ab"] == [False, True]
        view = extras.view("b", lambda _: None)
        assert view.offer(after(100, "extra"))
        for number in range(50):
            extras.allowed(number)
        assert len(extras._targets) == 3 and "b" in extras._targets  # its extra still runs
        view.close()
        await extras.aclose()

    run(main())


def test_the_result_never_waits_for_the_extra():
    async def main():
        extras, shown, loop = new(), [], asyncio.get_running_loop()
        await main_call(extras, 0.1)
        view, began = extras.view("t", shown.append), loop.time()
        assert view.offer(deaf(50, "extra"))
        assert await view.finish(after(0.5, "final")) == "final"
        assert loop.time() - began == pytest.approx(0.5)
        await asyncio.sleep(100)
        assert shown == ["final"]
        assert extras.allowed("t")

    run(main())


def test_one_at_a_time_also_while_a_cancelled_one_is_ending():
    async def main():
        extras = new()
        await main_call(extras, 0.1)
        first, second = (extras.view("t", lambda _: None) for _ in range(2))
        assert first.offer(deaf(10, "extra"))
        assert not first.offer(after(1, "extra")) and not second.offer(after(1, "extra"))
        await first.finish(after(0.1, "final"))
        assert not second.offer(after(1, "extra"))
        await asyncio.sleep(10)
        assert second.offer(after(1, "extra"))
        second.close()
        await extras.aclose()

    run(main())


def test_an_extra_never_replaces_something_newer():
    async def main():
        extras, shown = new(), []
        await main_call(extras, 0.1)
        view = extras.view("t", shown.append)
        view.offer(after(2, "old extra"))
        await asyncio.sleep(1)
        view.update("newer")
        await asyncio.sleep(2)
        assert view.offer(after(1, "new extra"))
        await asyncio.sleep(2)
        await view.finish(after(0.1, "final"))
        assert shown == ["newer", "new extra", "final"]
        assert not view.offer(after(1, "extra"))
        with pytest.raises(RuntimeError, match="final"):
            view.update("too late")
        with pytest.raises(RuntimeError, match="finished"):
            await view.finish(after(1, "again"))

    run(main())


@pytest.mark.parametrize("seed", range(5))
def test_random_traffic_never_goes_back(seed):
    async def main():
        pick, extras, running, peak = random.Random(seed), new(again_after=3), 0, 0
        offered = 0

        async def extra(number, seconds, kind):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            try:
                return await kind(seconds, number)()
            finally:
                running -= 1

        for _ in range(60):
            shown = []
            view = extras.view("t", shown.append)
            for number in range(1, 8):
                if pick.random() < 0.3:
                    view.update(number)
                else:
                    kind = pick.choice((after, deaf))
                    offered += view.offer(lambda n=number, k=kind: extra(n, pick.random() * 3, k))
                await asyncio.sleep(pick.random())
            await view.finish(after(pick.random() * 1.3, 99))
            await asyncio.sleep(pick.random() * 2)
            assert shown == sorted(shown) and shown[-1] == 99
        assert offered > 20 and peak == 1
        await extras.aclose()

    run(main())


def test_a_failing_extra_is_reported_and_nothing_else():
    async def main():
        errors, shown = [], []
        extras = new(on_error=errors.append)
        await main_call(extras, 0.1)
        view = extras.view("t", shown.append)
        broken = OSError("extra")
        view.offer(after(0.1, broken))
        await asyncio.sleep(0.2)
        assert await view.finish(after(0.1, "final")) == "final"
        assert errors == [broken] and shown == ["final"] and extras.allowed("t")

    run(main())


def test_without_a_listener_it_is_logged(caplog):
    async def main():
        extras = new()
        await main_call(extras, 0.1)
        extras.view("t", lambda _: None).offer(after(0, OSError("extra")))
        await asyncio.sleep(1)

    with caplog.at_level(logging.INFO):
        run(main())
    assert [str(record.exc_info[1]) for record in caplog.records] == ["extra"]


def test_a_failing_main_call_counts_only_if_it_was_slow():
    async def main():
        extras = new()
        await main_call(extras, 0.1)
        for seconds, allowed in ((0.1, True), (5, False)):
            view = extras.view("t", lambda _: None)
            view.offer(after(50, "extra"))
            with pytest.raises(OSError, match="main"):
                await view.finish(after(seconds, OSError("main")))
            await asyncio.sleep(0.1)
            assert extras.allowed("t") is allowed
            assert not extras._tasks

    run(main())


def test_a_cancelled_main_call_ends_the_extra_too():
    async def main():
        extras, shown = new(), []
        await main_call(extras, 0.1)
        view = extras.view("t", shown.append)
        view.offer(after(1, "extra"))
        finishing = asyncio.create_task(view.finish(after(9, "final")))
        await asyncio.sleep(0.5)
        finishing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await finishing
        await asyncio.sleep(2)
        assert shown == [] and not extras._tasks and extras.allowed("t")

    run(main())


def test_closing_waits_for_the_extras():
    async def main():
        extras = new()
        await main_call(extras, 0.1)
        extras.view("t", lambda _: None).offer(deaf(5, "extra"))
        await asyncio.sleep(1)
        await extras.aclose()
        assert not extras._tasks

    run(main())


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_extras_that_end_while_they_are_offered():
    async def main():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        extras, shown = new(), []
        await main_call(extras, 0.1)

        async def at_once():
            return "extra"

        view = extras.view("t", shown.append)
        assert view.offer(at_once) and shown == ["extra"]
        await asyncio.sleep(0)
        assert view.offer(at_once)
        await view.finish(after(0.1, "final"))
        assert shown == ["extra", "extra", "final"]

    run(main())


@pytest.mark.parametrize(
    "arguments", [{"fast": 0}, {"fast": 1, "again_after": -1}, {"fast": 1, "max_targets": 0}]
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must hold"):
        OptionalExtra(**arguments)
