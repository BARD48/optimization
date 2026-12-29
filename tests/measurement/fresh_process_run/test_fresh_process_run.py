import contextlib
import functools
import math
import operator
import os
import socket
import subprocess
import sys
import threading
import time

import pytest

from velopt.measurement.fresh_process_run import (
    FreshRunFailed,
    FreshRunTimeout,
    baseline,
    optimized,
    run_fresh,
)
from velopt.measurement.fresh_process_run.benchmark import MIB, hold

JOBS = """
import os, socket, subprocess, sys, time

class Job:
    def method(self):
        return 1
    @staticmethod
    def plain(value):
        return value + 1

def state(text):
    print("printed: " + text)
    return os.getpid(), os.getcwd(), sys.stdin.read(), os.environ.get("FRESH_TEST")

def leave():
    print("x" * 20000 + "last words", flush=True)
    os._exit(7)

def open_file():
    return open(os.devnull)

HOLD = '''
import socket, sys
socket.create_connection(("127.0.0.1", int(sys.argv[1]))).recv(1)
'''

def stay(port):
    # Two processes, each with an open connection as its sign of life.
    subprocess.Popen([sys.executable, "-c", HOLD, str(port)])
    with socket.create_connection(("127.0.0.1", port)):
        time.sleep(120)
"""


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    """A module that both this process and a new one can import."""
    (tmp_path / "fresh_run_jobs.py").write_text(JOBS)
    monkeypatch.syspath_prepend(str(tmp_path))
    import fresh_run_jobs

    yield fresh_run_jobs
    del sys.modules["fresh_run_jobs"]


def test_result_time_and_output_come_from_another_process(jobs, monkeypatch):
    monkeypatch.setenv("FRESH_TEST", "inherited")
    run = run_fresh(jobs.state, ("çöğ",))
    pid, folder, stdin, variable = run.value
    assert pid != os.getpid() and folder == os.getcwd()
    assert stdin == "" and variable == "inherited"
    assert run.output == "printed: çöğ"
    assert 0 <= run.seconds < 60 and run.cpu_seconds >= 0


def test_a_small_job_after_a_large_one_keeps_its_own_peak():
    large = baseline.run_here(hold, (96,))
    here = baseline.run_here(hold, (32,))
    assert here.peak_before >= large.peak_rss  # the larger one is still in the figure
    fresh = run_fresh(hold, (32,))
    assert fresh.value == here.value == 32 * MIB
    assert 30 * MIB < fresh.peak_rss - fresh.peak_before < 40 * MIB
    assert fresh.peak_rss < here.peak_rss


def test_what_can_be_called(jobs):
    assert optimized._address(jobs.Job.plain) == ("fresh_run_jobs", "Job.plain")
    assert optimized._address(jobs.Job) == ("fresh_run_jobs", "Job")
    assert optimized._address(sorted) == ("builtins", "sorted")


def _inner():
    def inside():
        return 1

    return inside


def test_what_a_new_process_could_not_find_is_refused_at_once(jobs, monkeypatch):
    def never(*args, **kwargs):
        raise AssertionError("no process may be started")

    monkeypatch.setattr(optimized.subprocess, "Popen", never)
    script = function_named("work", "__main__")
    renamed = function_named("gone", "fresh_run_jobs")
    for function, reason in [
        (lambda: 1, "define it in its module"),
        (_inner(), "define it in its module"),
        (script, "running script"),
        (renamed, "would not find it"),
        (function_named("work", "no_such_module_here"), "would not find it"),
        (jobs.Job().method, "would not find it"),
        (functools.partial(sorted, reverse=True), "no name"),
    ]:
        with pytest.raises(ValueError, match=reason):
            run_fresh(function)
    with pytest.raises(ValueError, match="arguments of sorted cannot be sent"):
        run_fresh(sorted, (lambda: 1,))
    for timeout in (0, -1, math.nan):
        with pytest.raises(ValueError, match="timeout"):
            run_fresh(sorted, ([],), timeout=timeout)


def function_named(name, module):
    def function():
        return None

    function.__name__ = function.__qualname__ = name
    function.__module__ = module
    return function


def test_an_error_brings_its_traceback():
    with pytest.raises(FreshRunFailed, match="it raised: ZeroDivisionError") as caught:
        run_fresh(operator.truediv, (1, 0))
    assert caught.value.error == "ZeroDivisionError"
    assert "Traceback" in caught.value.details
    assert any("Traceback" in note for note in caught.value.__notes__)


def test_even_an_exit_of_the_function_is_a_failure():
    with pytest.raises(FreshRunFailed, match="SystemExit: 0"):
        run_fresh(sys.exit, (0,))


def test_a_result_that_cannot_be_sent_is_an_error(jobs):
    with pytest.raises(FreshRunFailed, match="result cannot be sent back"):
        run_fresh(jobs.open_file)


def test_a_process_that_ends_without_an_answer_is_reported(jobs):
    with pytest.raises(FreshRunFailed, match="ended with code 7 and no answer") as caught:
        run_fresh(jobs.leave)
    assert caught.value.error is None
    assert caught.value.details.endswith("last words")
    assert len(caught.value.details) <= optimized.OUTPUT_TAIL


def test_a_timeout_ends_the_run():
    with pytest.raises(FreshRunTimeout, match=r"ended after 0\.2 s") as caught:
        run_fresh(time.sleep, (60,), timeout=0.2)
    assert isinstance(caught.value, TimeoutError)


class SignsOfLife:
    """Connections that the processes under test hold open. They close when a process ends."""

    def __init__(self, expected):
        self.server = socket.create_server(("127.0.0.1", 0))
        self.server.settimeout(60)
        self.port = self.server.getsockname()[1]
        self.expected, self.connections = expected, []

    def wait_until_all_live(self):
        while len(self.connections) < self.expected:
            self.connections.append(self.server.accept()[0])

    def assert_all_dead(self):
        assert len(self.connections) == self.expected
        for connection in self.connections:
            connection.settimeout(30)
            with contextlib.suppress(ConnectionResetError):  # how Windows shows it
                assert connection.recv(1) == b""

    def close(self):
        for connection in (*self.connections, self.server):
            connection.close()


@pytest.fixture
def life():
    signs = SignsOfLife(expected=2)
    yield signs
    signs.close()


@pytest.mark.parametrize("reason", ["timeout", "interrupt"])
def test_no_process_is_left_behind(jobs, life, monkeypatch, reason):
    class Patient(subprocess.Popen):
        """Its first limited wait ends when the child and its own child are up."""

        def wait(self, timeout=None):
            if timeout is not None and self.args[1] == "-P":
                life.wait_until_all_live()
                if reason == "interrupt":
                    raise KeyboardInterrupt
                raise subprocess.TimeoutExpired(self.args, timeout)
            return super().wait(timeout)

    monkeypatch.setattr(optimized.subprocess, "Popen", Patient)
    with pytest.raises(FreshRunTimeout if reason == "timeout" else KeyboardInterrupt):
        run_fresh(jobs.stay, (life.port,))
    life.assert_all_dead()


def test_the_child_ends_when_its_parent_is_killed(jobs, tmp_path, life):
    code = (
        f"import sys; sys.path.insert(0, {str(tmp_path)!r}); import fresh_run_jobs\n"
        "from velopt.measurement import run_fresh\n"
        f"run_fresh(fresh_run_jobs.stay, ({life.port},))\n"
    )
    parent = subprocess.Popen([sys.executable, "-c", code])
    try:
        life.wait_until_all_live()
    finally:
        parent.kill()
        parent.wait(30)
    if sys.platform == "win32":  # there only the child itself is promised to end
        _assert_one_closes(life)
    else:
        life.assert_all_dead()


def _assert_one_closes(life):
    import select

    ready, _, _ = select.select(life.connections, [], [], 30)
    assert ready


def test_runs_from_several_threads_do_not_mix():
    results = {}

    def work(number):
        results[number] = run_fresh(operator.mul, (number, 10)).value

    threads = [threading.Thread(target=work, args=(n,)) for n in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert results == {0: 0, 1: 10, 2: 20}
