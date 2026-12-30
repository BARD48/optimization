import asyncio

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.reliability.supervised_loops import Supervisor
from velopt.reliability.supervised_loops.benchmark import SUITE


def run(main):
    """On a clock that jumps to the next timer; checks that no task is left."""

    async def checked():
        await main()
        await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    run_virtual(checked(), start=0)


DOWN = ConnectionError("down")


def failing(log, error=DOWN, after=0.0):
    async def body():
        log.append(asyncio.get_running_loop().time())
        await asyncio.sleep(after)
        raise error

    return body


def test_restarts_come_after_doubling_delays_up_to_a_limit():
    async def main():
        starts = []
        supervisor = Supervisor(first_delay=1, max_delay=8, good_run=60)
        supervisor.add("bad", failing(starts))
        async with supervisor:
            await asyncio.sleep(40)
            state = supervisor.states()["bad"]
        assert starts == [0, 1, 3, 7, 15, 23, 31, 39]
        assert (state.running, state.starts, state.failures) == (False, 8, 8)
        assert state.last_error == "ConnectionError: down"

    run(main)


def test_a_good_run_makes_the_delay_short_again():
    async def main():
        starts, lengths = [], iter([0, 0, 0, 100, 0, 0, 9999])

        async def body():
            starts.append(asyncio.get_running_loop().time())
            await asyncio.sleep(next(lengths))
            raise ValueError

        supervisor = Supervisor(first_delay=1, good_run=60)
        supervisor.add("moody", body)
        async with supervisor:
            await asyncio.sleep(8)
            assert supervisor.states()["moody"].failures == 3
            await asyncio.sleep(60)  # it runs well by now
            assert supervisor.states()["moody"].failures == 0
            await asyncio.sleep(500)
        assert starts == [0, 1, 3, 7, 108, 110, 114]

    run(main)


def test_the_other_loops_are_not_disturbed():
    async def main():
        ticks = []

        async def good():
            while True:
                ticks.append(1)
                await asyncio.sleep(1)

        supervisor = Supervisor()
        supervisor.add("bad", failing([]))
        supervisor.add("good", good)
        async with supervisor:
            await asyncio.sleep(99.5)
            state = supervisor.states()["good"]
        assert len(ticks) == 100
        assert (state.running, state.starts, state.failures, state.last_error) == (True, 1, 0, None)

    run(main)


def test_a_loop_that_returns_is_started_again():
    async def main():
        starts = []

        async def body():
            starts.append(1)

        supervisor = Supervisor(first_delay=1)
        supervisor.add("short", body)
        async with supervisor:
            await asyncio.sleep(3.5)
            assert supervisor.states()["short"].last_error == "it returned"
        assert len(starts) == 3

    run(main)


def test_a_cancellation_from_inside_does_not_end_the_loop():
    async def main():
        starts = []

        async def body():
            starts.append(1)
            helper = asyncio.create_task(asyncio.sleep(3600))
            await asyncio.sleep(0)
            helper.cancel()
            await helper  # raises CancelledError, although nobody cancelled this loop

        supervisor = Supervisor(first_delay=1)
        supervisor.add("confused", body)
        async with supervisor:
            await asyncio.sleep(3.5)
            assert supervisor.states()["confused"].last_error == "CancelledError"
        assert len(starts) == 3

    run(main)


def test_the_end_cancels_running_and_resting_loops_and_lets_them_clean_up():
    async def main():
        log = []

        async def running():
            try:
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(1)
                log.append("cleaned up")

        async def swallows():
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                log.append("swallowed")

        supervisor = Supervisor(first_delay=100, max_delay=100, alarm=print)
        supervisor.add("running", running)
        supervisor.add("resting", failing(log))
        supervisor.add("swallows", swallows)
        with pytest.raises(LookupError):
            async with supervisor:
                await asyncio.sleep(10)
                raise LookupError  # the service failed; the loops end all the same
        assert sorted(map(str, log)) == ["0.0", "cleaned up", "swallowed"]
        assert asyncio.get_running_loop().time() == 11
        assert not any(state.running for state in supervisor.states().values())

    run(main)


def test_a_loop_that_does_not_end_is_not_waited_for_without_limit():
    async def main():
        ended = asyncio.Event()

        async def stubborn():
            while not ended.is_set():
                try:
                    await ended.wait()
                except asyncio.CancelledError:
                    continue

        supervisor = Supervisor(stop_timeout=5)
        supervisor.add("stubborn", stubborn)
        async with supervisor:
            await asyncio.sleep(1)
        assert asyncio.get_running_loop().time() == 6
        assert supervisor.states()["stubborn"].running
        ended.set()
        await asyncio.sleep(1)

    run(main)


def test_the_alarm_is_raised_once_per_trouble():
    async def main():
        alarms, broken = [], [True]

        async def body():
            if broken[0]:
                raise OSError("disk")
            await asyncio.sleep(100)
            raise OSError("disk again")

        supervisor = Supervisor(
            first_delay=1,
            max_delay=4,
            good_run=10,
            alarm=lambda *what: alarms.append(what),
            alarm_after=3,
            watch_every=1,
        )
        supervisor.add("job", body)
        async with supervisor:
            await asyncio.sleep(2.5)
            assert alarms == []  # two failures are not a pattern
            await asyncio.sleep(30)
            assert alarms == [("job", "ended 3 times in a row, last: OSError: disk")]
            broken[0] = False
            await asyncio.sleep(50)
            broken[0] = True
            await asyncio.sleep(100)
            assert len(alarms) == 2

    run(main)


def test_a_silent_loop_raises_the_alarm_from_outside():
    async def main():
        alarms, stuck = [], asyncio.Event()

        async def body():
            for _ in range(20):
                supervisor.beat("poll")
                await asyncio.sleep(1)
            await stuck.wait()
            while True:
                supervisor.beat("poll")
                await asyncio.sleep(1)

        supervisor = Supervisor(alarm=lambda *what: alarms.append(what), watch_every=1)
        supervisor.add("poll", body, silent_after=5)
        supervisor.add("no beat expected", asyncio.Event().wait)
        async with supervisor:
            await asyncio.sleep(23)
            assert alarms == [] and supervisor.states()["poll"].seconds_since_beat == 4
            await asyncio.sleep(20)
            assert alarms == [("poll", "silent for 6 s")]
            stuck.set()
            await asyncio.sleep(20)
        assert len(alarms) == 1

    run(main)


def test_a_failing_alarm_is_repeated_and_does_not_end_the_watcher():
    async def main():
        calls = []

        def alarm(name, reason):
            calls.append(name)
            if len(calls) < 3:
                raise ConnectionError("no route")

        supervisor = Supervisor(alarm=alarm, alarm_after=1, watch_every=10)
        supervisor.add("bad", failing([], after=1))
        async with supervisor:
            await asyncio.sleep(100)
        assert calls == ["bad"] * 3

    run(main)


def test_a_loop_added_late_starts_at_once():
    async def main():
        starts = []
        async with Supervisor() as supervisor:
            await asyncio.sleep(5)
            supervisor.add("late", failing(starts))
            await asyncio.sleep(0.5)
        assert starts == [5]
        with pytest.raises(RuntimeError, match="once"):
            await supervisor.__aenter__()

    run(main)


def test_wrong_arguments():
    for wrong in (
        {"first_delay": 0},
        {"first_delay": 5, "max_delay": 4},
        {"watch_every": 0},
        {"good_run": -1},
        {"alarm_after": 0},
        {"stop_timeout": -1},
    ):
        with pytest.raises(ValueError):
            Supervisor(**wrong)
    supervisor = Supervisor()
    supervisor.add("a", failing([]))
    with pytest.raises(ValueError, match="already"):
        supervisor.add("a", failing([]))
    with pytest.raises(ValueError, match="silent_after"):
        supervisor.add("b", failing([]), silent_after=0)


def test_the_benchmark_handles_more_items():
    plan = SUITE.datasets["small"]()
    bare, supervised = (variant.run(plan) for variant in SUITE.variants)
    assert SUITE.equivalent(bare, supervised)
    count = SUITE.observe
    assert count(bare)["items_handled"] < count(supervised)["items_handled"]
