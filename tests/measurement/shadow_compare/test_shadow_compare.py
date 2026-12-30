import threading
from datetime import UTC, datetime, timedelta, timezone

import pytest

from velopt.measurement.shadow_compare import ShadowCounts, ShadowRunner
from velopt.measurement.shadow_compare.baseline import switched

START = datetime(2030, 1, 1, tzinfo=UTC)
LATER = START + timedelta(days=7)


def shadow(old, new, **options):
    """Compares every call at a fixed time, unless told otherwise."""
    defaults = {"until": LATER, "sample": 1, "max_pending": 1000, "now": lambda: START}
    return ShadowRunner(old, new, **(defaults | options))


@pytest.fixture(autouse=True)
def no_thread_is_left():
    yield
    assert not [thread for thread in threading.enumerate() if thread.name == "shadow"]


def fail_with(error):
    def fail(*args, **kwargs):
        raise error

    return fail


# the caller gets the old outcome, whatever the new function does -------------------------------


@pytest.mark.parametrize(
    "new",
    [
        lambda value: value,
        lambda value: "wrong",
        lambda: "wrong arguments",
        fail_with(ValueError("new")),
        fail_with(SystemExit(3)),
        fail_with(KeyboardInterrupt()),
    ],
)
def test_the_old_value_is_returned_itself(new):
    result = object()
    with shadow(lambda value: result, new, snapshot=lambda value: value) as call:
        assert all(call(1) is result for _ in range(5))
    assert call.counts == ShadowCounts(calls=5, compared=5, different=5)


def test_the_old_exception_is_raised_itself():
    error = LookupError("old")
    with shadow(fail_with(error), lambda: "fine") as call:
        with pytest.raises(LookupError) as caught:
            call()
        assert caught.value is error
    assert call.counts == ShadowCounts(calls=1, compared=1, different=1)


@pytest.mark.parametrize(
    ("old", "new", "different"),
    [
        (KeyError("a"), KeyError("b"), 0),
        (KeyError("a"), LookupError("a"), 1),
        (LookupError("a"), KeyError("a"), 1),
    ],
)
def test_exceptions_are_compared_by_type(old, new, different):
    with shadow(fail_with(old), fail_with(new)) as call, pytest.raises(type(old)):
        call()
    assert call.counts == ShadowCounts(calls=1, compared=1, different=different)


def test_an_interruption_of_the_old_function_passes_through():
    old = fail_with(KeyboardInterrupt())
    with shadow(old, lambda: 1) as call, pytest.raises(KeyboardInterrupt):
        call()
    assert call.counts == ShadowCounts(calls=1)


def test_a_difference_is_reported_with_everything_needed_to_repeat_it():
    seen = []
    with shadow(lambda a, *, b: a + b, lambda a, *, b: a - b, on_difference=seen.append) as call:
        assert call(5, b=0) == 5
        assert call(5, b=2) == 7
    assert call.counts == ShadowCounts(calls=2, compared=2, different=1)
    (difference,) = seen
    assert (difference.args, difference.kwargs) == ((5,), {"b": 2})
    assert (difference.old, difference.new) == (7, 3)


def test_functions_and_callers_that_change_their_data_do_not_disturb_each_other():
    go = threading.Event()

    def old(items):
        items.append("old")
        return items

    def new(items):
        assert go.wait(10)
        items.append("old")
        return items

    given = ["given"]
    with shadow(old, new) as call:
        result = call(given)
        assert result is given and given == ["given", "old"]
        result.append("changed by the caller")
        go.set()
    assert given == ["given", "old", "changed by the caller"]
    assert call.counts == ShadowCounts(calls=1, compared=1)


# how much is compared --------------------------------------------------------------------------


def compared(**options):
    seen = []

    def new(number):
        seen.append(number)
        return number

    with shadow(lambda number: number, new, **options) as call:
        assert [call(number) for number in range(1000)] == list(range(1000))
    assert call.counts == ShadowCounts(calls=1000, compared=len(seen))
    return seen


def test_the_sample():
    assert compared(sample=0) == []
    assert compared(sample=1) == list(range(1000))
    some = compared(sample=0.2, seed=1)
    assert 120 < len(some) < 280
    assert compared(sample=0.2, seed=1) == some != compared(sample=0.2, seed=2)


def test_nothing_is_compared_after_the_end():
    now = [LATER - timedelta(seconds=1)]
    with shadow(int, int, now=lambda: now[0]) as call:
        call(1)
        now[0] = LATER
        assert call(2) == 2
        # The same moment in another time zone.
        now[0] = LATER.astimezone(timezone(timedelta(hours=5)))
        assert call(3) == 3
    assert call.counts == ShadowCounts(calls=3, compared=1)


def test_calls_are_dropped_when_the_thread_is_busy():
    started, go = threading.Event(), threading.Event()

    def slow(number):
        started.set()
        assert go.wait(10)
        return number

    with shadow(lambda number: number, slow, max_pending=2) as call:
        assert call(0) == 0
        assert started.wait(10)
        assert [call(number) for number in range(1, 6)] == [1, 2, 3, 4, 5]
        assert call.counts == ShadowCounts(calls=6, dropped=4)
        go.set()
    assert call.counts == ShadowCounts(calls=6, compared=2, dropped=4)


def test_a_new_function_that_hangs_holds_up_nobody():
    go = threading.Event()
    call = shadow(lambda: "old", lambda: go.wait(20))
    try:
        assert [call() for _ in range(3)] == ["old"] * 3
        assert call.close(wait=0.01) is False
        assert call() == "old"
    finally:
        go.set()
    assert call.close(wait=10) is True


# errors of the comparison ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "options",
    [
        {"equal": fail_with(ValueError())},
        {"snapshot": fail_with(ValueError())},
        {"now": fail_with(ValueError())},
    ],
)
def test_errors_of_the_helpers_are_only_counted(options):
    with shadow(lambda number: number, lambda number: number, **options) as call:
        assert [call(number) for number in range(3)] == [0, 1, 2]
    assert call.counts == ShadowCounts(calls=3, errors=3)


@pytest.mark.parametrize("error", [ValueError(), SystemExit()])
def test_an_error_while_reporting_does_not_end_the_thread(error):
    with shadow(lambda: 1, lambda: 2, on_difference=fail_with(error)) as call:
        assert [call(), call()] == [1, 1]
    assert call.counts == ShadowCounts(calls=2, compared=2, different=2, errors=2)


def test_a_result_that_cannot_be_copied_is_returned_all_the_same():
    with shadow(lambda: (n for n in range(3)), lambda: None) as call:
        assert list(call()) == [0, 1, 2]
    assert call.counts == ShadowCounts(calls=1, errors=1)


# life ------------------------------------------------------------------------------------------


def test_closing_finishes_what_was_accepted_and_keeps_the_old_function():
    call = shadow(lambda number: number, lambda number: number)
    for number in range(50):
        call(number)
    assert call.close() is True and call.close() is True
    assert call(1) == 1
    assert call.counts == ShadowCounts(calls=51, compared=50)


def test_it_may_be_closed_by_the_first_difference():
    done = threading.Event()

    def report(difference):
        call.close()
        done.set()

    call = shadow(lambda: 1, lambda: 2, on_difference=report)
    call()
    assert done.wait(10)
    assert call() == 1 and call.close()
    assert call.counts == ShadowCounts(calls=2, compared=1, different=1)


def test_several_threads_give_exact_counts():
    barrier, wrong = threading.Barrier(8), []

    def work():
        barrier.wait(10)
        for number in range(200):
            if call(number) != number:
                wrong.append(number)

    with shadow(lambda n: n, lambda n: n if n % 10 else -1, max_pending=50) as call:
        threads = [threading.Thread(target=work, daemon=True) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        assert not any(thread.is_alive() for thread in threads)
    counts = call.counts
    assert not wrong and counts.calls == 1600 and counts.errors == 0
    assert counts.compared + counts.dropped == 1600 and counts.compared >= 50


# arguments and baseline ------------------------------------------------------------------------


async def coroutine_function():
    return None


@pytest.mark.parametrize(
    "pair", [(coroutine_function, print), (print, coroutine_function)], ids=["old", "new"]
)
def test_coroutine_functions_are_refused(pair):
    with pytest.raises(TypeError, match="coroutine"):
        ShadowRunner(*pair, until=LATER)


@pytest.mark.parametrize(
    "wrong", [{"until": datetime(2030, 1, 1)}, {"sample": 1.1}, {"sample": -1}, {"max_pending": 0}]
)
def test_wrong_options_are_refused(wrong):
    with pytest.raises(ValueError):
        shadow(int, int, **wrong)


def test_a_switch_hands_the_mistake_to_the_caller():
    assert switched(str, repr, use_new=False)("a") == "a"
    assert switched(str, repr, use_new=True)("a") == "'a'"
