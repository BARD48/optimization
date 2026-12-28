import threading

import pytest

from velopt.reliability.warmup_before_ready import Warmup
from velopt.reliability.warmup_before_ready.baseline import ReadyAtOnce


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_once_with_many_callers():
    ran, states = [], []
    release = threading.Event()

    def operation():
        ran.append(1)
        release.wait(5)

    warmup = Warmup(operation, timeout=5)
    assert warmup.state().reason == "warm-up is running" and not warmup.state().ready
    threads = [threading.Thread(target=lambda: states.append(warmup.wait())) for _ in range(8)]
    for thread in threads:
        thread.start()
    release.set()
    for thread in threads:
        thread.join(5)
    assert len(ran) == 1 and [s.ready for s in states] == [True] * 8
    assert warmup.wait().attempts == 1


def test_a_failure_is_reported_and_retried_after_a_pause():
    clock, results = Clock(), [ConnectionError("no model server"), None]

    def operation():
        outcome = results.pop(0)
        if outcome:
            raise outcome

    warmup = Warmup(operation, retry_after=5, clock=clock)
    state = warmup.wait()
    assert not state.ready and state.reason == "ConnectionError: no model server"
    assert warmup.wait().attempts == 1
    clock.now += 5
    state = warmup.wait()
    assert state.ready and state.attempts == 2 and state.reason == ""


def test_the_time_limit_and_a_late_success():
    clock, release = Clock(), threading.Event()
    warmup = Warmup(lambda: release.wait(5), timeout=0.01, retry_after=0, clock=clock)
    assert not warmup.wait().ready
    clock.now += 1
    assert "still runs" in warmup.state().reason and warmup.state().attempts == 1
    release.set()
    running = warmup._running
    if running is not None:
        assert running.done.wait(5)
    state = warmup.state()
    assert state.ready and state.seconds == 1


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_an_interrupted_operation_does_not_leave_it_running():
    def stop():
        raise SystemExit

    warmup = Warmup(stop, retry_after=60, clock=Clock())
    state = warmup.wait()
    assert not state.ready and state.reason == "the operation was interrupted"
    for thread in threading.enumerate():
        if thread.name == "warmup":
            thread.join(5)  # so that its exit is reported here and not in some later test


def test_a_new_process_warms_up_again():
    ran = []
    warmup = Warmup(lambda: ran.append(1))
    warmup.wait()
    warmup._pid -= 1  # as seen by a forked child
    assert warmup.wait().ready and len(ran) == 2


def test_arguments_and_baseline():
    for options in ({"timeout": 0}, {"retry_after": -1}):
        with pytest.raises(ValueError):
            Warmup(lambda: None, **options)
    ran = []
    assert ReadyAtOnce(lambda: ran.append(1)).wait().ready and ran == []
