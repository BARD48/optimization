import random
from dataclasses import replace

import pytest

from velopt.measurement.reference_work import ReferencedRun, ReferenceWork, comparable, fixed_work
from velopt.measurement.reference_work import optimized as module
from velopt.measurement.reference_work.benchmark import SUITE, Machine


def on(machine, **options):
    return ReferenceWork(work=lambda: machine.do(1.0), clock=machine.clock, **options)


def job(machine, *speeds):
    """A hundred units of work, spread evenly over the given speeds."""

    def run():
        for speed in speeds:
            machine.speed = speed
            machine.do(100 / len(speeds))
        return "done"

    return run


def record(before, after, *, max_drift=0.1, version=1):
    return ReferencedRun(None, 5.0, before, after, max_drift, version)


def test_a_steady_machine_gives_a_valid_run():
    machine = Machine()
    machine.speed = 0.5
    run = on(machine).run(job(machine, 0.5))
    assert run.result == "done" and run.seconds == 200
    assert (run.before, run.after, run.drift, run.valid) == (2, 2, 0, True)
    assert run.relative == 100


@pytest.mark.parametrize(("speed", "valid"), [(0.95, True), (0.8, False), (1.25, False)])
def test_a_change_during_the_run_makes_it_invalid_in_both_directions(speed, valid):
    machine = Machine()
    run = on(machine).run(job(machine, 1.0, speed))
    assert run.valid is valid
    assert run.drift == pytest.approx(max(speed, 1 / speed) - 1)


def test_the_bound_itself_is_still_valid():
    assert record(1.0, 1.25, max_drift=0.25).valid
    assert record(1.25, 1.0, max_drift=0.25).valid
    assert not record(1.0, 1.26, max_drift=0.25).valid


def test_the_reference_work_is_outside_of_the_measured_time():
    machine, order = Machine(), []

    def work():
        order.append("reference")
        machine.do(7)

    def run():
        order.append("run")
        machine.do(3)

    done = ReferenceWork(work=work, repeats=2, clock=machine.clock).run(run)
    assert done.seconds == 3 and (done.before, done.after) == (7, 7)
    assert order == ["reference"] * 2 + ["run"] + ["reference"] * 2


def test_an_interruption_of_one_repeat_does_not_count():
    machine, times = Machine(), iter((9.0, 1.0, 4.0, 1.0, 30.0, 1.0))
    done = ReferenceWork(work=lambda: machine.do(next(times)), repeats=3, clock=machine.clock).run(
        lambda: None
    )
    assert (done.before, done.after) == (1, 1) and done.valid


def test_a_change_between_two_runs_makes_them_incomparable():
    machine = Machine()
    reference = on(machine)
    first = reference.run(job(machine, 1.0))
    machine.speed = 0.7
    second = reference.run(job(machine, 0.7))
    assert first.valid and second.valid
    assert not comparable(first, second) and comparable(first, first)
    assert first.relative == pytest.approx(second.relative)


def test_what_is_comparable():
    good = record(1.0, 1.05)
    assert comparable(good, record(1.08, 1.0))
    assert not comparable(good, record(1.12, 1.12))
    assert not comparable(good, record(1.0, 1.05, version=2))
    assert not comparable(good, record(1.0, 2.0))
    # Each pair of times is near, but the first and the last are not.
    assert not comparable(record(1.0, 1.09), record(1.09, 1.18))
    wide = replace(good, max_drift=0.5)
    assert comparable(wide, replace(wide, after=1.4))
    assert not comparable(good, replace(wide, after=1.4))  # the smaller bound counts


def test_an_error_of_the_run_is_passed_on():
    machine = Machine()

    def broken():
        raise OSError("away")

    with pytest.raises(OSError, match="away"):
        on(machine).run(broken)


def test_the_fixed_work_is_always_the_same_and_notices_if_it_is_not(monkeypatch):
    random.seed(1)
    fixed_work()
    fixed_work()
    monkeypatch.setattr(module, "_ANSWER", "00000000")
    with pytest.raises(RuntimeError, match="instead of 00000000"):
        fixed_work()


def test_the_real_work_and_the_real_clock_go_together():
    run = ReferenceWork(repeats=2).run(lambda: 42)
    assert run.result == 42 and run.version == module.WORK_VERSION
    assert run.before > 0 and run.after > 0 and run.seconds >= 0 and run.drift >= 0


def test_a_clock_that_stands_still_is_noticed():
    with pytest.raises(RuntimeError, match="coarse"):
        ReferenceWork(clock=lambda: 5.0, work=lambda: None).seconds()


@pytest.mark.parametrize("wrong", [{"max_drift": 0}, {"max_drift": float("nan")}, {"repeats": 0}])
def test_wrong_arguments_are_refused(wrong):
    with pytest.raises(ValueError, match="must be"):
        ReferenceWork(**wrong)


def test_only_checked_runs_are_all_near_the_truth():
    speeds = SUITE.datasets["small"]()
    trusting, checking = (variant.run(speeds) for variant in SUITE.variants)
    assert SUITE.equivalent(trusting, checking)
    assert checking.worst_error <= 0.1 < trusting.worst_error
    assert len(checking.accepted) > len(speeds) / 10
