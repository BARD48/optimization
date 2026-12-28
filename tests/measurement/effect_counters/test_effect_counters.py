import threading

import pytest

from velopt.measurement.effect_counters import (
    WorkCounter,
    WorkMissing,
    baseline,
    require_work,
)


@pytest.fixture
def counter():
    return WorkCounter()


@pytest.mark.parametrize(
    "expected", [5, (5, 5), (1, None), (None, 5), (None, None), (0, 10)], ids=repr
)
def test_a_run_that_did_its_work_is_valid(counter, expected):
    with require_work(counter, rows=expected):
        counter.add("rows", 2)
        counter.add("rows", 3)
    assert counter.counts() == {"rows": 5}


@pytest.mark.parametrize(
    ("expected", "message"),
    [
        (4, "rows: 5, expected 4"),
        (6, "rows: 5, expected 6"),
        ((6, None), "rows: 5, expected at least 6"),
        ((None, 4), "rows: 5, expected 0 to 4"),
        ((6, 9), "rows: 5, expected 6 to 9"),
    ],
)
def test_other_work_makes_the_run_invalid(counter, expected, message):
    with pytest.raises(WorkMissing) as caught, require_work(counter, rows=expected):
        counter.add("rows", 5)
    assert str(caught.value) == message


def test_work_that_was_never_counted_is_missing(counter):
    with (
        pytest.raises(WorkMissing, match="rows: 0, expected at least 1"),
        require_work(counter, rows=(1, None)),
    ):
        pass


def test_every_mismatch_is_named(counter):
    with pytest.raises(WorkMissing) as caught, require_work(counter, a=1, b=2, c=3):
        counter.add("b", 2)
    assert str(caught.value) == "a: 0, expected 1; c: 0, expected 3"


def test_work_outside_of_the_block_does_not_count(counter):
    counter.add("rows", 100)
    with pytest.raises(WorkMissing, match="rows: 0"), require_work(counter, rows=100):
        pass
    with require_work(counter, rows=1):
        counter.add("rows")


def test_blocks_may_be_nested(counter):
    with require_work(counter, rows=3):
        counter.add("rows")
        with require_work(counter, rows=2):
            counter.add("rows", 2)


def test_an_error_of_the_block_is_not_replaced(counter):
    with pytest.raises(KeyError), require_work(counter, rows=1):
        raise KeyError("x")


def test_a_wrapped_function_counts_what_it_returned(counter):
    load = counter.counting("rows", lambda n: list(range(n)), amount=len)
    calls = counter.counting("calls", load)
    assert calls(4) == [0, 1, 2, 3] and calls(0) == []
    assert counter.counts() == {"rows": 4, "calls": 2}


def test_a_call_that_fails_is_not_work(counter):
    def broken():
        raise OSError

    with pytest.raises(OSError):
        counter.counting("calls", broken)()
    assert counter.counts() == {}


def test_a_wrapped_function_keeps_its_name(counter):
    def fetch():
        """Get it."""
        return 1

    counted = counter.counting("calls", fetch)
    assert counted.__name__ == "fetch" and counted.__doc__ == "Get it."


def test_no_count_is_lost_between_threads(counter):
    start = threading.Barrier(8)

    def work():
        start.wait(10)
        for _ in range(2000):
            counter.add("rows")

    threads = [threading.Thread(target=work) for _ in range(8)]
    with require_work(counter, rows=16_000):
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
            assert not thread.is_alive()


def test_the_counts_are_a_copy(counter):
    counter.add("rows")
    counter.counts()["rows"] = 99
    assert counter.counts() == {"rows": 1}


@pytest.mark.parametrize("expected", [-1, (5, 4), (-1, None)], ids=repr)
def test_impossible_expectations_are_refused_before_the_run(counter, expected):
    ran = []
    with pytest.raises(ValueError, match="rows"), require_work(counter, rows=expected):
        ran.append(1)
    assert not ran


def test_a_block_without_expectations_is_refused(counter):
    with pytest.raises(ValueError, match="expected"), require_work(counter):
        pass
    with pytest.raises(ValueError, match="negative"):
        counter.add("rows", -1)


def test_the_clock_accepts_a_run_without_work():
    result, seconds = baseline.timed(lambda: None)
    assert result is None and seconds >= 0
