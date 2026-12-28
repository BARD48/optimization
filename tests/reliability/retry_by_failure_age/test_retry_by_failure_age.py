import asyncio
import concurrent.futures

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.reliability.retry_by_failure_age import (
    baseline,
    retry_quick_failures,
    retry_quick_failures_async,
)

OK = "answer"


class Result:
    """What happened to one call: how it ended, when each attempt began and what it was given."""

    def __init__(self):
        self.value = self.error = None
        self.attempts, self.overloads = [], []
        self.seconds = 0.0


def plain(script, **options):
    result, now = Result(), 0.0

    def sleep(seconds):
        nonlocal now
        now += seconds

    def call(left):
        seconds, end = script[len(result.attempts)]
        result.attempts.append((round(now, 6), round(left, 6)))
        sleep(seconds)
        if isinstance(end, BaseException):
            raise end
        return end

    options = {"repeatable": True, "on_overload": result.overloads.append, **options}
    try:
        result.value = retry_quick_failures(call, clock=lambda: now, sleep=sleep, **options)
    except Exception as error:
        result.error = error
    result.seconds = now
    return result


def asynchronous(script, **options):
    result = Result()

    async def main():
        loop = asyncio.get_running_loop()
        began = loop.time()

        async def call(left):
            seconds, end = script[len(result.attempts)]
            result.attempts.append((round(loop.time() - began, 6), round(left, 6)))
            await asyncio.sleep(seconds)
            if isinstance(end, BaseException):
                raise end
            return end

        given = {"repeatable": True, "on_overload": result.overloads.append, **options}
        try:
            result.value = await retry_quick_failures_async(call, clock=loop.time, **given)
        except Exception as error:
            result.error = error
        result.seconds = loop.time() - began

    run_virtual(main(), strict=True)
    return result


both = pytest.mark.parametrize("run", [plain, asynchronous])


@both
def test_a_call_that_works_is_made_once(run):
    result = run([(5, OK)])
    assert result.value == OK and result.attempts == [(0, 30)] and result.overloads == []


@both
def test_a_quick_failure_is_tried_once_more(run):
    result = run([(0.2, ConnectionResetError()), (3, OK)], pause=0.5)
    assert result.value == OK
    assert result.attempts == [(0, 30), (0.7, 29.3)] and result.overloads == []


@both
def test_a_slow_failure_is_not_and_counts_as_overload(run):
    error = TimeoutError("no answer")
    result = run([(8, error), (1, OK)])
    assert result.error is error and len(result.attempts) == 1
    assert result.overloads == [pytest.approx(8)]
    assert error.__notes__ == ["not repeated: it took 8 s to fail, which means overload"]
    assert result.seconds == pytest.approx(8)


@both
@pytest.mark.parametrize(("age", "attempts"), [(0, 2), (1.9, 2), (2.1, 1)])
def test_the_border_between_quick_and_slow(run, age, attempts):
    result = run([(age, ConnectionError()), (0, OK)], quick=2)
    assert len(result.attempts) == attempts


@both
def test_twice_is_enough(run):
    first, second = ConnectionResetError("first"), ConnectionResetError("second")
    result = run([(0, first), (0, second), (0, OK)])
    assert result.error is second and len(result.attempts) == 2 and result.overloads == []
    assert second.__notes__ == ["not repeated: it was the second attempt"]


@both
def test_overload_at_the_second_attempt_is_reported_as_well(run):
    result = run([(0, ConnectionError()), (6, TimeoutError())])
    assert result.overloads == [pytest.approx(6)] and isinstance(result.error, TimeoutError)


@both
def test_a_call_with_effects_is_never_repeated(run):
    result = run([(0, ConnectionError("cut")), (0, OK)], repeatable=False)
    assert str(result.error) == "cut" and len(result.attempts) == 1
    assert "not repeatable" in result.error.__notes__[0]


@both
def test_other_errors_are_raised_as_they_are(run):
    for seconds in (0, 9):
        error = KeyError("wrong")
        result = run([(seconds, error), (0, OK)])
        assert result.error is error and len(result.attempts) == 1
        assert result.overloads == [] and not hasattr(error, "__notes__")


@both
def test_without_time_for_a_second_attempt_there_is_none(run):
    result = run([(0.5, ConnectionError()), (0, OK)], total=2, pause=1.5)
    assert len(result.attempts) == 1 and "no time" in result.error.__notes__[0]


def test_the_total_time_is_enforced_for_coroutines():
    result = asynchronous([(100, OK)], total=7)
    assert isinstance(result.error, TimeoutError) and result.seconds == pytest.approx(7)
    assert result.overloads == [pytest.approx(7)] and len(result.attempts) == 1
    result = asynchronous([(0.9, ConnectionError()), (100, OK)], total=7, pause=1)
    assert isinstance(result.error, TimeoutError) and result.seconds == pytest.approx(7)
    assert result.attempts == [(0, 7), (1.9, 5.1)]


def test_the_total_time_holds_even_if_time_limits_are_not_transient():
    result = asynchronous([(100, OK)], total=7, transient=(ConnectionError,))
    assert isinstance(result.error, TimeoutError) and result.seconds == pytest.approx(7)
    assert result.overloads == []


@pytest.mark.parametrize("moment", [0.1, 0.35])
def test_a_cancellation_passes_during_the_call_and_during_the_pause(moment):
    async def main():
        attempts, overloads = 0, []

        async def call(left):
            nonlocal attempts
            attempts += 1
            await asyncio.sleep(0.2)
            raise ConnectionError

        loop = asyncio.get_running_loop()
        task = asyncio.create_task(
            retry_quick_failures_async(
                call, repeatable=True, pause=0.3, on_overload=overloads.append, clock=loop.time
            )
        )
        await asyncio.sleep(moment)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert attempts == 1 and overloads == []

    run_virtual(main(), strict=True)


def test_a_cancelled_future_is_not_repeated_even_if_all_errors_are_transient():
    result = plain([(0, concurrent.futures.CancelledError()), (0, OK)], transient=(Exception,))
    assert isinstance(result.error, concurrent.futures.CancelledError)
    assert len(result.attempts) == 1


def test_the_usual_way_repeats_a_slow_failure():
    attempts = []

    def call(left):
        attempts.append(left)
        raise TimeoutError

    with pytest.raises(TimeoutError):
        baseline.retry_every_failure(call, sleep=lambda _: None)
    assert len(attempts) == 2


@both
@pytest.mark.parametrize(
    "options",
    [
        {"quick": 0},
        {"quick": 30},
        {"pause": -1},
        {"transient": (BaseException,)},
        {"transient": (asyncio.CancelledError,)},
    ],
)
def test_wrong_arguments(run, options):
    result = run([(0, OK)], **options)
    assert isinstance(result.error, ValueError) and result.attempts == []
