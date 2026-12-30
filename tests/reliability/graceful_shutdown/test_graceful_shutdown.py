import asyncio
import random
import signal
import time

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.reliability.graceful_shutdown import Shutdown, Stopping
from velopt.reliability.graceful_shutdown.benchmark import SUITE


def run(coroutine):
    """On a clock that jumps, so an hour costs nothing."""
    return run_virtual(coroutine, start=0)


def outcomes(report):
    return {step.name: step.outcome for step in report.steps}


def sleeper(seconds, log=None, name="", error=None):
    async def close():
        await asyncio.sleep(seconds)
        if error:
            raise error
        if log is not None:
            log.append(name)

    return close


def test_the_phases_come_in_order():
    async def main():
        now, log = asyncio.get_running_loop().time, []
        shutdown = Shutdown(30, drain_delay=5)
        shutdown.add("a", sleeper(1, log, "a"), timeout=2)
        shutdown.add("b", sleeper(1, log, "b"), timeout=2)

        async def request(seconds, name):
            with shutdown.work():
                await asyncio.sleep(seconds)
                log.append(name)

        long = asyncio.create_task(request(12, "long request"))
        await asyncio.sleep(1)
        assert shutdown.ready
        stopping = asyncio.create_task(shutdown.run())
        await asyncio.sleep(3)
        assert not shutdown.ready
        late = asyncio.create_task(request(1, "arrived while draining"))
        await asyncio.sleep(3)
        with pytest.raises(Stopping), shutdown.work():
            pytest.fail("no work after the drain delay")
        report = await stopping
        await asyncio.gather(long, late)
        assert log == ["arrived while draining", "long request", "a", "b"]
        assert report.clean and report.seconds == pytest.approx(13) and now() == pytest.approx(14)

    run(main())


def test_a_failing_a_hanging_and_a_broken_step_do_not_stop_the_others():
    async def main():
        log, error = [], OSError("disk")
        shutdown = Shutdown(20)
        shutdown.add("fails", sleeper(0, error=error), timeout=1)
        shutdown.add("hangs", sleeper(3600), timeout=4)
        shutdown.add("no coroutine", lambda: None, timeout=1)
        shutdown.add("cancels itself", sleeper(0, error=asyncio.CancelledError()), timeout=1)
        shutdown.add("good", sleeper(1, log, "good"), timeout=2)
        report = await shutdown.run()
        assert outcomes(report) == {
            "fails": "failed",
            "hangs": "timed out",
            "no coroutine": "failed",
            "cancels itself": "failed",
            "good": "done",
        }
        assert report.steps[0].error is error and isinstance(report.steps[2].error, TypeError)
        assert log == ["good"] and not report.clean
        assert report.seconds == pytest.approx(5)

    run(main())


def test_running_work_cannot_take_the_time_of_the_closing_steps():
    async def main():
        log = []
        shutdown = Shutdown(20, drain_delay=2)
        shutdown.add("close", sleeper(4.9, log, "close"), timeout=5)

        async def request():
            try:
                with shutdown.work():
                    await asyncio.sleep(3600)
            finally:
                log.append("cleaned up")

        tasks = [asyncio.create_task(request()) for _ in range(3)]
        await asyncio.sleep(0)
        report = await shutdown.run()
        assert report.abandoned == 3 and not report.clean
        assert log == ["cleaned up"] * 3 + ["close"]
        assert report.seconds <= 20
        assert all(task.cancelled() for task in tasks)

    run(main())


def test_a_step_that_ignores_its_cancellation_is_left_behind():
    async def main():
        ended = asyncio.Event()

        async def stubborn():
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                await asyncio.sleep(100)
                ended.set()
                raise ValueError("nobody listens") from None

        shutdown = Shutdown(10)
        shutdown.add("stubborn", stubborn, timeout=3)
        shutdown.add("next", sleeper(1), timeout=3)
        report = await shutdown.run()
        assert outcomes(report) == {"stubborn": "timed out", "next": "done"}
        assert report.seconds == pytest.approx(4) and not ended.is_set()
        await ended.wait()

    run(main())


@pytest.mark.parametrize(
    ("second_at", "expected", "abandoned", "seconds"),
    [
        (1, {"a": "skipped", "b": "skipped"}, 1, 1),  # while draining
        (4, {"a": "skipped", "b": "skipped"}, 1, 4),  # while work is finished
        (8, {"a": "interrupted", "b": "skipped"}, 0, 8),  # in the first step
    ],
)
def test_a_second_request_ends_every_wait(second_at, expected, abandoned, seconds):
    async def main():
        shutdown = Shutdown(60, drain_delay=3)
        shutdown.add("a", sleeper(5), timeout=6)
        shutdown.add("b", sleeper(5), timeout=6)

        async def request():
            with shutdown.work():
                await asyncio.sleep(7)

        task = asyncio.create_task(request())
        await asyncio.sleep(0)
        shutdown.request()
        stopping = asyncio.create_task(shutdown.run())
        await asyncio.sleep(second_at)
        shutdown.request()
        report = await stopping
        await asyncio.wait({task})
        assert outcomes(report) == expected and report.abandoned == abandoned
        assert report.seconds == pytest.approx(seconds)

    run(main())


def test_the_budget_counts_from_the_signal_and_not_from_run():
    async def main():
        shutdown = Shutdown(10)
        shutdown.add("a", sleeper(5), timeout=6)
        shutdown.add("b", sleeper(1), timeout=3)
        shutdown.request()
        await asyncio.wait_for(shutdown.wait(), 1)
        await asyncio.sleep(9)
        report = await shutdown.run()
        assert outcomes(report) == {"a": "timed out", "b": "skipped"}
        assert report.seconds == pytest.approx(10)

    run(main())


def test_random_stops_stay_within_the_budget():
    async def one(pick):
        shutdown = Shutdown(20, drain_delay=pick.choice([0, 3]))
        for number in range(pick.randrange(6)):
            error = pick.choice([None, None, OSError()])
            close = sleeper(pick.choice([0, 1, 2.9, 3.1, 999]), error=error)
            shutdown.add(str(number), close, timeout=3)

        async def request(seconds):
            with shutdown.work():
                await asyncio.sleep(seconds)

        seconds = [pick.choice([0, 1, 10, 999]) for _ in range(pick.randrange(5))]
        tasks = [asyncio.create_task(request(length)) for length in seconds]
        await asyncio.sleep(0)
        report = await shutdown.run()
        assert report.seconds <= 20 + 1e-6
        assert report.abandoned == sum(task.cancelled() for task in tasks)
        assert all(task.done() for task in tasks)
        await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}  # nothing is left running

    async def main():
        pick = random.Random(5)
        for _ in range(60):
            await one(pick)

    run(main())


def test_the_real_clock():
    async def main():
        shutdown = Shutdown(0.2, drain_delay=0.02)
        for name in "ab":
            shutdown.add(name, sleeper(3600), timeout=0.05)
        start = time.monotonic()
        report = await shutdown.run()
        assert outcomes(report) == {"a": "timed out", "b": "timed out"}
        # Far from an hour is the point; the margin is for a busy machine.
        assert time.monotonic() - start < 3

    asyncio.run(asyncio.wait_for(main(), 5))


def test_signals_reach_the_loop_and_the_old_handlers_come_back():
    before = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}

    async def main():
        shutdown = Shutdown(5)
        shutdown.add("slow", sleeper(3600), timeout=4)
        inside = signal.getsignal(signal.SIGINT)
        with shutdown.listen():
            signal.raise_signal(signal.SIGTERM)
            await shutdown.wait()
            stopping = asyncio.create_task(shutdown.run())
            for _ in range(5):
                await asyncio.sleep(0)
            signal.raise_signal(signal.SIGINT)
            assert outcomes(await stopping) == {"slow": "interrupted"}
        assert signal.getsignal(signal.SIGINT) is inside

    asyncio.run(asyncio.wait_for(main(), 5))
    assert {number: signal.getsignal(number) for number in before} == before


def test_wrong_use():
    for budget, delay in ((0, 0), (-1, 0), (5, 5), (5, -1)):
        with pytest.raises(ValueError):
            Shutdown(budget, drain_delay=delay)
    shutdown = Shutdown(10, drain_delay=2)
    shutdown.add("a", sleeper(0), timeout=5)
    with pytest.raises(ValueError, match="budget"):
        shutdown.add("b", sleeper(0), timeout=4)
    with pytest.raises(ValueError, match="positive"):
        shutdown.add("b", sleeper(0), timeout=0)

    async def twice():
        empty = Shutdown(1)
        assert (await empty.run()).clean
        with pytest.raises(RuntimeError, match="once"):
            await empty.run()

    run(twice())


def test_the_benchmark_shows_steps_the_usual_way_leaves_open():
    stops = SUITE.datasets["small"]()
    usual, phases = (SUITE.observe(variant.run(stops)) for variant in SUITE.variants)
    assert usual["closed_in_time"] < phases["closed_in_time"] < phases["steps"]
