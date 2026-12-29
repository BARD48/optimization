import asyncio
import contextlib
import inspect

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.cancellation_sweep import (
    BaselineFailed,
    CancelSweepTooLong,
    Trial,
    sweep_cancellations,
)
from velopt.measurement.cancellation_sweep.baseline import cancel_once_after
from velopt.measurement.cancellation_sweep.benchmark import Pool, lease


def sweep(make, **options):
    return run_virtual(sweep_cancellations(make, **options), strict=True)


def nothing():
    return []


def test_the_fault_at_the_inner_await_is_found_and_the_corrected_pool_passes():
    faulty = sweep(lambda: lease(Pool(careful=False), 3))
    assert len(faulty.failures) == 2  # the two awaits of _prepare
    assert all("Pool._prepare" in failure.place for failure in faulty.failures)
    assert all(failure.problems == ("1 connection lost",) for failure in faulty.failures)
    sound = sweep(lambda: lease(Pool(), 3))
    assert sound.problems == () and len(sound.runs) == len(faulty.runs)


def test_one_cancellation_at_one_moment_misses_it():
    async def run():
        return await cancel_once_after(lease(Pool(careful=False), 3), turns=3)

    assert run_virtual(run()) == []


def lines_of_awaits(function, word="await"):
    source, first = inspect.getsourcelines(function)
    return {first + number for number, line in enumerate(source) if word in line}


def test_every_suspension_point_is_reached():
    async def inner():
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    async def operation():
        await asyncio.sleep(0)
        await inner()
        await asyncio.sleep(0.01)
        async with asyncio.timeout(5):
            await asyncio.sleep(0)

    report = sweep(lambda: Trial(operation, nothing), depth=5)
    assert report.problems == ()
    for function in (inner, operation):
        for line in lines_of_awaits(function, "await "):
            assert any(f".py:{line})" in place for place in report.places), (line, report.places)


def test_the_arrival_of_a_result_is_a_point_of_its_own():
    """The classic loss: the lease is granted, and the caller is cancelled before it takes it."""

    def make():
        held = []

        def grant(future):
            if not future.done():
                held.append("lease")
                future.set_result("lease")

        async def operation():
            future = asyncio.get_running_loop().create_future()
            asyncio.get_running_loop().call_later(1, grant, future)
            try:
                await future
            except asyncio.CancelledError:
                raise  # "nothing was granted", believes the author
            held.pop()

        return Trial(operation, lambda: ["lease lost"] if held else [])

    report = sweep(make)
    assert [failure.problems for failure in report.failures] == [("lease lost",)]
    assert len(report.places) == 1


def test_a_long_wait_costs_no_turns_in_real_time():
    async def operation():
        await asyncio.sleep(0.02)
        await asyncio.sleep(0.02)

    async def run():
        return await sweep_cancellations(lambda: Trial(operation, nothing))

    report = asyncio.run(asyncio.wait_for(run(), 20))
    assert len(report.places) == 2 and len(report.runs) < 12


def test_tasks_of_the_operation_get_turns_of_their_own_while_it_waits():
    """The grant happens in another task, between two timers, while the operation only waits."""

    def make():
        held = []

        async def acquire():
            await asyncio.sleep(1)
            held.append("lease")  # granted
            await asyncio.sleep(1)  # and not yet handed over

        async def operation():
            await asyncio.shield(asyncio.create_task(acquire()))
            held.pop()

        async def check():
            await asyncio.sleep(5)  # let the shielded task end
            return ["lease lost"] if held else []

        return Trial(operation, check)

    report = sweep(make, time_limit=30)
    # One turn at each step of the other task, although the operation never moved.
    cancelled = [run for run in report.runs if run.ending == "cancelled"]
    assert len(cancelled) >= 4 and len(report.places) == 1
    early, late = cancelled[0].problems, cancelled[-1].problems
    assert any(line.startswith("task left over:") for line in early) and "lease lost" not in early
    assert late == ("lease lost",)


def test_a_swallowed_cancellation_is_reported():
    async def operation():
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.sleep(0)

    report = sweep(lambda: Trial(operation, nothing))
    assert [run.ending for run in report.runs] == ["swallowed", "finished"]
    assert "swallowed" in report.problems[0]


def test_an_operation_that_goes_on_waiting_is_reported_and_not_waited_for_ever():
    async def operation():
        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            await asyncio.get_running_loop().create_future()

    report = sweep(lambda: Trial(operation, nothing), time_limit=1)
    assert any("did not end within" in line for line in report.problems)


def test_a_cancellation_turned_into_another_error_is_reported():
    async def operation():
        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            raise OSError("closed") from None

    report = sweep(lambda: Trial(operation, nothing))
    assert report.runs[0].ending == "raised" and "OSError: closed" in report.problems[0]


def test_a_task_left_behind_is_reported_and_ended():
    async def operation():
        child = asyncio.create_task(asyncio.sleep(1000))
        await asyncio.sleep(0)
        child.cancel()
        await asyncio.wait({child})

    report = sweep(lambda: Trial(operation, nothing))
    assert any("task left over: sleep" in line for line in report.problems)


def test_a_check_that_would_hang_has_a_limit_and_may_raise():
    async def operation():
        await asyncio.sleep(0)

    calls = []

    async def hang():
        calls.append(1)
        if len(calls) > 1:
            await asyncio.get_running_loop().create_future()

    report = sweep(lambda: Trial(operation, hang), time_limit=1)
    assert "the check did not finish" in report.problems[0]

    def fails():
        calls.append(1)
        assert len(calls) != 4, "counter left up"

    calls.clear()
    calls.extend([1, 1])
    report = sweep(lambda: Trial(operation, fails))
    assert "check: counter left up" in report.problems[0]


def cleanup_pool():
    free = [1]

    async def operation():
        connection = free.pop()
        try:
            await asyncio.sleep(0)
        finally:
            await asyncio.sleep(0)  # tell the server, not protected
            free.append(connection)

    return Trial(operation, lambda: [] if free else ["lost in cleanup"])


def test_a_second_cancellation_during_cleanup_is_an_option():
    plain = sweep(cleanup_pool)
    assert len(plain.failures) == 1  # cancelled while already cleaning up
    twice = sweep(cleanup_pool, cancel_again=True)
    second = [run for run in twice.runs if run.again is not None and run.problems]
    assert second and all(run.turn == 1 for run in second)


def test_state_is_fresh_for_every_run_and_closed_again():
    made, closed = [], []

    def make():
        number = len(made)
        made.append(number)

        async def operation():
            await asyncio.sleep(0)

        return Trial(operation, nothing, lambda: closed.append(number))

    report = sweep(make, repeats=3)
    assert made == closed and len(made) == 1 + len(report.runs) == 7


def test_the_baseline_has_to_pass_first():
    async def fails():
        raise KeyError("missing")

    async def ends():
        await asyncio.sleep(0)

    with pytest.raises(BaselineFailed, match="KeyError"):
        sweep(lambda: Trial(fails, nothing))
    with pytest.raises(BaselineFailed, match="broken"):
        sweep(lambda: Trial(ends, lambda: "broken"))

    async def never():
        await asyncio.get_running_loop().create_future()

    with pytest.raises(BaselineFailed, match="did not move"):
        sweep(lambda: Trial(never, nothing), time_limit=1)


def test_an_endless_operation_and_wrong_options():
    async def spin():
        for _ in range(50):
            await asyncio.sleep(0)

    with pytest.raises(CancelSweepTooLong):
        sweep(lambda: Trial(spin, nothing), max_turns=10)
    for options in ({"repeats": 0}, {"max_turns": 0}, {"time_limit": 0}):
        with pytest.raises(ValueError):
            sweep(lambda: Trial(spin, nothing), **options)


def test_cancelling_the_sweep_ends_the_running_trial():
    ended = []

    async def operation():
        try:
            await asyncio.sleep(100)
        finally:
            ended.append(True)

    async def run():
        sweeping = asyncio.create_task(sweep_cancellations(lambda: Trial(operation, nothing)))
        await asyncio.sleep(0.01)
        sweeping.cancel()
        await asyncio.wait({sweeping}, timeout=5)
        await asyncio.sleep(0)
        assert sweeping.cancelled() and ended == [True]

    asyncio.run(run())
