import subprocess
import sys

import pytest

from velopt.reliability.resumable_steps import PlanChanged, StepLog, TooManyAttempts
from velopt.reliability.resumable_steps.baseline import run_all
from velopt.reliability.resumable_steps.benchmark import SUITE


class PowerCut(BaseException):
    """Not an ``Exception``, so nothing on the way can swallow it."""


def plan(log, crash_in=None):
    """Four steps that show in their result what they got; one of them is interrupted once."""
    left = [crash_in]

    def make(name):
        def step(state):
            log.append(name)
            state["seen"].append(name)  # a half-done change must not reach the next attempt
            if left[0] == name:
                left[0] = None
                raise PowerCut
            return {"seen": state["seen"], "pair": (name, len(state["seen"]))}

        return step

    return [(name, make(name)) for name in "abcd"]


FINAL = {"seen": ["start", *"abcd"], "pair": ["d", 5]}


@pytest.mark.parametrize("crash_in", "abcd")
def test_a_job_interrupted_in_any_step_ends_the_same(tmp_path, crash_in):
    ran = []
    steps = plan(ran, crash_in)
    with StepLog(tmp_path / "s.db") as log, pytest.raises(PowerCut):
        log.run("job", steps, {"seen": ["start"]})
    with StepLog(tmp_path / "s.db") as log:  # a new process would open the file again
        assert log.done("job") == list("abcd"[: "abcd".index(crash_in)])
        assert log.run("job", steps, {"seen": ["start"]}) == FINAL
    assert ran == sorted([*"abcd", crash_in])


@pytest.mark.parametrize("stop_after", [1, 2, 3])
def test_a_crash_right_after_a_step_was_written(tmp_path, stop_after, monkeypatch):
    ran, writes = [], []
    save = StepLog._save

    def save_then_die(self, *values):
        save(self, *values)
        writes.append(1)
        if len(writes) == 2 * stop_after:
            raise PowerCut

    with monkeypatch.context() as patch, StepLog(tmp_path / "s.db") as log:
        patch.setattr(StepLog, "_save", save_then_die)
        with pytest.raises(PowerCut):
            log.run("job", plan(ran), {"seen": ["start"]})
    with StepLog(tmp_path / "s.db") as log:
        assert log.run("job", plan(ran), {"seen": ["start"]}) == FINAL
    assert ran == list("abcd")  # nothing ran twice


def test_a_crash_between_a_step_and_its_write_repeats_only_that_step(tmp_path, monkeypatch):
    ran, writes = [], []
    save = StepLog._save

    def die_before_saving(self, *values):
        writes.append(1)
        if len(writes) == 4:  # begin a, end a, begin b, end b
            raise PowerCut
        save(self, *values)

    with StepLog(tmp_path / "s.db") as log:
        with monkeypatch.context() as patch:
            patch.setattr(StepLog, "_save", die_before_saving)
            with pytest.raises(PowerCut):
                log.run("job", plan(ran), {"seen": ["start"]})
        assert log.run("job", plan(ran), {"seen": ["start"]}) == FINAL
    assert ran == list("abbcd")


def test_a_complete_job_returns_its_result_without_running(tmp_path):
    ran = []
    with StepLog(tmp_path / "s.db") as log:
        first = log.run("job", plan(ran), {"seen": ["start"]})
        assert first == log.run("job", plan(ran), {"seen": ["start"]}) == FINAL
        assert ran == list("abcd")
        log.forget("job")
        assert log.done("job") == []
        assert log.run("job", plan(ran), {"seen": ["start"]}) == FINAL
    assert ran == list("abcdabcd")


def test_jobs_do_not_mix():
    with StepLog(":memory:") as log:
        for number in range(3):
            assert log.run(f"job-{number}", [("double", lambda n: n * 2)], number) == number * 2
        assert log.run("nothing to do", [], {"a": 1}) == {"a": 1}


def test_a_step_that_never_finishes_is_given_up():
    ran = []

    def poison(state):
        ran.append(state)
        raise PowerCut

    with StepLog(":memory:", max_attempts=3) as log:
        steps = [("fine", lambda state: state + 1), ("poison", poison)]
        for _ in range(3):
            with pytest.raises(PowerCut):
                log.run("job", steps, 1)
        for _ in range(2):
            with pytest.raises(TooManyAttempts, match="'poison' was begun 3 times"):
                log.run("job", steps, 1)
    assert ran == [2, 2, 2]


def test_a_job_that_advances_is_not_given_up():
    failures = dict.fromkeys("abcdef", 2)

    def make(name):
        def step(state):
            if failures[name]:
                failures[name] -= 1
                raise PowerCut
            return state + name

        return step

    steps = [(name, make(name)) for name in "abcdef"]
    with StepLog(":memory:", max_attempts=3) as log:
        for _ in range(12):  # far more than three interruptions altogether
            with pytest.raises(PowerCut):
                log.run("job", steps, "")
        assert log.run("job", steps, "") == "abcdef"


def test_changed_steps_or_input_are_noticed():
    def boom(state):
        raise PowerCut

    def keep(state):
        return state

    with StepLog(":memory:") as log:
        with pytest.raises(PowerCut):
            log.run("job", [("a", keep), ("b", keep), ("c", boom)], 1)
        for names in (["b", "a", "c"], ["new", "a", "b", "c"], ["a"], []):
            with pytest.raises(PlanChanged):
                log.run("job", [(name, keep) for name in names], 1)
        with pytest.raises(PlanChanged, match="another state"):
            log.run("job", [("a", keep), ("b", keep)], 2)
        # Steps that are not done yet may change.
        assert log.run("job", [("a", keep), ("b", keep), ("other", keep), ("more", keep)], 1) == 1


def test_two_workers_on_one_job_do_not_both_write(tmp_path):
    path = tmp_path / "s.db"

    def overtaken(state):
        with StepLog(path) as other:
            other.run("job", [("a", lambda state: "other")], 0)
        return "mine"

    with StepLog(path) as log:
        with pytest.raises(RuntimeError, match="another worker"):
            log.run("job", [("a", overtaken)], 0)
        assert log.run("job", [("a", overtaken)], 0) == "other"


def test_a_killed_process(tmp_path):
    path = tmp_path / "s.db"
    code = (
        "import os, sys\n"
        "from velopt.reliability.resumable_steps import StepLog\n"
        "steps = [('a', lambda state: [*state, 'a']), ('b', lambda state: os._exit(7))]\n"
        "StepLog(sys.argv[1]).run('job', steps, [])\n"
    )
    done = subprocess.run([sys.executable, "-c", code, str(path)], timeout=20, check=False)
    assert done.returncode == 7
    with StepLog(path) as log:
        assert log.done("job") == ["a"]
        steps = [("a", lambda state: pytest.fail("is done")), ("b", lambda state: [*state, "b"])]
        assert log.run("job", steps, []) == ["a", "b"]


def test_wrong_use():
    with pytest.raises(ValueError):
        StepLog(":memory:", max_attempts=0)
    with StepLog(":memory:") as log:
        with pytest.raises(ValueError, match="differ"):
            log.run("job", [("a", str), ("a", str)])
        with pytest.raises(TypeError):
            log.run("job", [("a", lambda state: object())])
        assert log.done("job") == []


def test_the_benchmark_runs_fewer_steps():
    plan_of_job = SUITE.datasets["small"]()
    top, resumed = (variant.run(plan_of_job) for variant in SUITE.variants)
    assert top.result == resumed.result
    assert resumed.steps_run == 8 + 2 < top.steps_run
    assert run_all([], "x") == "x"
