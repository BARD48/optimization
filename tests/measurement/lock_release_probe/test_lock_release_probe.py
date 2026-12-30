import sys
import threading

import pytest

from velopt.measurement.lock_release_probe import baseline, optimized, releases_lock
from velopt.measurement.lock_release_probe.benchmark import CASES, python_loop

HAS_LOCK = getattr(sys, "_is_gil_enabled", lambda: True)()
needs_a_lock = pytest.mark.skipif(not HAS_LOCK, reason="this interpreter has no global lock")
needs_two = pytest.mark.skipif(optimized._processors() < 2, reason="one processor cannot tell")


@pytest.fixture(autouse=True)
def no_thread_is_left():
    yield
    assert not [thread for thread in threading.enumerate() if thread.name == "lock-probe"]


@needs_a_lock
@needs_two
@pytest.mark.parametrize("name", CASES)
def test_known_calls_are_told_apart(name):
    found = releases_lock(CASES[name].call)
    # A machine without a free processor may leave it open, but may not give the wrong answer.
    assert found.releases in (CASES[name].releases, None)
    if not CASES[name].releases:
        assert found.share < optimized.RELEASED


@pytest.mark.parametrize(
    ("share", "releases"),
    [
        (0.0, False),
        (0.02, False),
        (0.021, None),
        (0.099, None),
        (0.1, True),
        (1.0, True),
        (3, True),
    ],
)
def test_the_limits_of_the_decision(share, releases):
    result = optimized._judged(share)
    assert result.releases is releases and result.share == share and result.reason


class FakeCounter:
    """Gives the speeds that the test wrote down: alone, during, alone, during, ..."""

    def __init__(self, speeds):
        self.speeds, self.asked = iter(speeds), 0

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return None

    def speed(self, action, seconds):
        self.asked += 1
        return next(self.speeds)


@pytest.fixture
def machine(monkeypatch):
    monkeypatch.setattr(optimized, "_processors", lambda: 8)
    monkeypatch.setattr(sys, "_is_gil_enabled", lambda: True, raising=False)

    def prepare(speeds):
        counter = FakeCounter(speeds)
        monkeypatch.setattr(optimized, "_Counter", counter)
        return counter

    return prepare


def test_a_clear_answer_ends_after_the_wanted_rounds(machine):
    counter = machine([1000.0] * 100)
    found = releases_lock(lambda: None, rounds=4)
    assert found.releases is True and found.share == 1 and counter.asked == 1 + 2 * 4


def test_one_disturbed_round_does_not_change_the_answer(machine):
    machine([1000, 1, 1000, 900, 1000, 1, 1000, 1, 1000, 1, 1000])
    assert releases_lock(lambda: None, rounds=5).releases is False


def test_an_unclear_answer_takes_more_rounds_and_then_stays_open(machine):
    counter = machine([1000, 50] * 50)
    found = releases_lock(lambda: None, rounds=3)
    assert found.releases is None and found.share == 0.05 and "sure" in found.reason
    assert counter.asked == 1 + 2 * 9


def test_the_faster_neighbour_counts(machine):
    machine([10, 5, 1000, 5, 10, 5, 1000])
    assert releases_lock(lambda: None, rounds=3).releases is False


def test_an_interpreter_without_a_lock_needs_no_trial(monkeypatch):
    monkeypatch.setattr(sys, "_is_gil_enabled", lambda: False, raising=False)
    calls = []
    found = releases_lock(lambda: calls.append(1))
    assert found.releases is True and "without a global lock" in found.reason and not calls


@needs_a_lock
def test_one_processor_cannot_tell(monkeypatch):
    monkeypatch.setattr(optimized, "_processors", lambda: 1)
    found = releases_lock(lambda: None)
    assert found.releases is None and "second processor" in found.reason


@needs_a_lock
@needs_two
def test_an_exception_passes_through_and_the_thread_ends():
    with pytest.raises(ZeroDivisionError):
        releases_lock(lambda: 1 / 0)


def test_wrong_options_are_refused():
    with pytest.raises(ValueError, match="rounds"):
        releases_lock(lambda: None, rounds=2)
    with pytest.raises(ValueError, match="length"):
        releases_lock(lambda: None, seconds=0)


def test_the_guess_is_wrong_for_native_code_that_keeps_the_lock():
    assert baseline.releases_lock(sorted) and baseline.releases_lock(sum)
    assert not baseline.releases_lock(python_loop)
