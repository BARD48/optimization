import json
import subprocess
import sys
import threading

import pytest

from velopt.concurrency.warm_child import (
    JobFailed,
    WarmWorker,
    WorkerCrashed,
    WorkerTimeout,
    baseline,
    optimized,
)

MODULE = """
import os, sys, time

HELD = []


def job(value, data):
    if value == "raise":
        raise LookupError("no such page")
    if value == "crash":
        os._exit(3)
    if value == "hang":
        time.sleep(60)
    if value == "print":
        print("noise on stdout")
        os.write(1, b"more noise")
        assert sys.stdin.read() == ""
    if value == "not json":
        return {1, 2}, b""
    if value == "hold":
        HELD.append(b"x" * 80_000_000)
    if isinstance(value, list):
        return value, data[::-1]
    return os.getpid(), data
"""


@pytest.fixture
def function(tmp_path, monkeypatch):
    (tmp_path / "jobs_of_the_test.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    before = set(threading.enumerate())
    yield "jobs_of_the_test:job"
    left = set(threading.enumerate()) - before
    for thread in left:
        thread.join(10)
    assert not any(thread.is_alive() for thread in left)


def test_one_child_does_all_the_jobs_and_survives_errors(function):
    with WarmWorker(function) as worker:
        first = worker.call()
        value = [1.5, None, "grüße ✓", {"a": [True]}]
        large = bytes(range(256)) * 8000
        assert worker.call(value, large) == (value, large[::-1])
        assert worker.call(["empty"], b"") == (["empty"], b"")
        with pytest.raises(JobFailed, match="LookupError: no such page"):
            worker.call("raise")
        with pytest.raises(JobFailed, match="TypeError"):
            worker.call("not json")
        with pytest.raises(TypeError):
            worker.call({1, 2})  # refused here, before the child hears of it
        assert worker.call("print") == first == worker.call()
        assert worker.started == 1
        process = worker._child.process
    assert process.returncode == 0  # it was asked to end and waited for
    with pytest.raises(RuntimeError, match="closed"):
        worker.call()
    worker.close()


def test_a_crash_and_a_hang_cost_only_their_own_job(function):
    with WarmWorker(function) as worker:
        worker.call()
        crashed = worker._child.process
        with pytest.raises(WorkerCrashed, match="exit code 3"):
            worker.call("crash")
        assert crashed.returncode == 3
        assert worker.call(["next"], b"ab") == (["next"], b"ba") and worker.started == 2

        hanging = worker._child.process
        with pytest.raises(WorkerTimeout, match=r"0\.1 s"):
            worker.call("hang", timeout=0.1)
        assert hanging.returncode is not None and hanging.stdout.closed
        assert worker.call(["next"], b"ab") == (["next"], b"ba") and worker.started == 3


@pytest.mark.slow  # starts several processes
def test_a_child_is_replaced_after_its_jobs_and_when_it_holds_too_much(function):
    with WarmWorker(function, max_jobs=2) as worker:
        starts = []
        for _ in range(3):
            worker.call([])
            starts.append(worker.started)
        assert starts == [1, 1, 2]
    with WarmWorker(function, max_memory=70_000_000) as worker:
        worker.call([])
        worker.call([])
        assert worker.started == 1
        worker.call("hold")
        assert worker._child is None
        worker.call([])
        assert worker.started == 2


def test_an_idle_child_ends_and_the_next_job_starts_another(function):
    with WarmWorker(function, idle=0.05) as worker:
        worker.call([])
        child = worker._child
        if child is not None:
            child.watcher.join(10)
            assert child.process.returncode == 0
        assert worker._child is None
        assert worker.call(["again"], b"ab") == (["again"], b"ba") and worker.started == 2


def test_a_child_that_dies_between_jobs_is_not_an_error(function):
    with WarmWorker(function) as worker:
        worker.call([])
        worker._child.process.kill()
        worker._child.process.wait(10)
        assert worker.call(["next"], b"ab") == (["next"], b"ba") and worker.started == 2


def test_threads_take_turns(function):
    results = {}
    with WarmWorker(function) as worker:

        def use(number):
            results[number] = [worker.call([number, n], b"ab") for n in range(20)]

        threads = [threading.Thread(target=use, args=(number,)) for number in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        assert worker.started == 1
    assert results == {i: [([i, n], b"ba") for n in range(20)] for i in range(5)}


@pytest.mark.slow  # starts several processes
def test_the_answers_are_those_of_a_process_per_job(function):
    usual = baseline.ProcessPerJob(function)
    with WarmWorker(function) as worker:
        assert usual.call(["x"], b"abc") == worker.call(["x"], b"abc")
        with pytest.raises(JobFailed, match="LookupError: no such page"):
            usual.call("raise")


def test_the_child_ends_when_its_parent_goes_away(function):
    child = subprocess.Popen(
        [sys.executable, "-P", optimized.__file__], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    hello = {"function": function, "path": sys.path, "memory": True}
    child.stdin.write(optimized._frame(hello, b""))
    child.stdin.flush()
    assert optimized._receive(child.stdout) == ({}, b"")
    out, _ = child.communicate(timeout=10)  # closes the pipe, as the end of the parent does
    assert out == b"" and child.returncode == 0


@pytest.mark.slow  # starts several processes
def test_a_function_that_is_not_there(function):
    for wrong in ("jobs_of_the_test:nothing", "no_module_of_this_name:job"):
        with WarmWorker(wrong) as worker, pytest.raises(JobFailed, match="Error"):
            worker.call()


def test_wrong_arguments_and_a_worker_that_was_never_used():
    for wrong in ("json", ":dumps", "json:", ""):
        with pytest.raises(ValueError, match="package"):
            WarmWorker(wrong)
    for wrong in ({"timeout": 0}, {"idle": 0}, {"max_jobs": 0}):
        with pytest.raises(ValueError, match="must hold"):
            WarmWorker("json:dumps", **wrong)
    with WarmWorker("json:dumps") as worker:
        assert worker.started == 0


def test_the_memory_of_this_process_is_known():
    held = optimized._memory_held()
    assert held is not None and 1_000_000 < held < 10**12
    assert json.loads(json.dumps(held)) == held
