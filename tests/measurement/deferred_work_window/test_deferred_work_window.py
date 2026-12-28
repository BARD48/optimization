import math

import pytest

from velopt.measurement.deferred_work_window import settled_cost
from velopt.measurement.deferred_work_window.baseline import cost_of_call
from velopt.measurement.deferred_work_window.benchmark import SUITE


class System:
    """Made-up time; ``idle`` is used every second, planted work when its moment comes."""

    def __init__(self, idle=0.0, late=0.0):
        self.now = self.used = 0.0
        self.idle, self.late = idle, late
        self.jobs = []

    def sleep(self, seconds):
        self.pass_time(seconds + self.late)  # real sleeps overshoot

    def pass_time(self, seconds):
        self.now += seconds
        self.used += self.idle * seconds
        for job in [job for job in self.jobs if job[0] <= self.now]:
            self.used += job[1]
            self.jobs.remove(job)

    def operation(self, at_once, *jobs, takes=0.0):
        def run():
            self.used += at_once
            self.jobs += [(self.now + delay, cost) for delay, cost in jobs]
            self.pass_time(takes)
            return "done"

        return run

    def cost(self, run, **options):
        options = {"window": 10.0, "clock": lambda: self.now, "sleep": self.sleep} | options
        return settled_cost(run, lambda: self.used, **options)


def test_late_work_is_found():
    system = System()
    result = system.cost(system.operation(5, (2.5, 7), (6.5, 1)))
    assert result.settled and result.cost == 13
    assert (result.during, result.later, result.result) == (5, 8, "done")
    assert result.slices == (0, 0, 7, 0, 0, 0, 1, 0, 0, 0)
    system = System()
    assert cost_of_call(system.operation(5, (2.5, 7)), lambda: system.used) == ("done", 5)


def test_without_late_work_both_ways_agree():
    one, two = System(), System()
    assert one.cost(one.operation(5)).cost == cost_of_call(two.operation(5), lambda: two.used)[1]


@pytest.mark.parametrize("late", [0.0, 0.3])
def test_the_idle_use_is_taken_off(late):
    system = System(idle=2.0, late=late)
    result = system.cost(system.operation(5, (2.5, 7), takes=2.0), tolerance=1e-9)
    assert result.settled and result.cost == pytest.approx(12)
    assert result.during == pytest.approx(5)


def test_an_operation_that_costs_nothing_costs_nothing():
    system = System(idle=1.0)
    result = system.cost(system.operation(0), tolerance=1e-9)
    assert result.settled and result.cost == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize(
    ("moment", "settled"), [(1.5, True), (7.5, True), (8.5, False), (9.5, False)]
)
def test_a_window_that_ends_too_early_is_reported(moment, settled):
    system = System()
    result = system.cost(system.operation(5, (moment, 7)))
    assert result.settled is settled
    assert result.cost == (12 if settled else None)
    assert result.during + result.later == 12
    assert ("longer window" in result.reason) is not settled


def test_more_quiet_slices_ask_for_more_proof():
    system = System()
    result = system.cost(system.operation(0, (6.5, 1)), quiet=4)
    assert not result.settled and "slice 7 of 10" in result.reason


def test_unsteady_idle_use_does_not_count_as_work():
    system = System()
    system.jobs = [(1.5, 3.0), (18.5, 2.0)]  # a small job now and then, one in the reference
    assert system.cost(system.operation(5)).settled


def test_a_counter_that_starts_over_is_refused():
    values = iter([5.0, 6.0, 1.0])
    with pytest.raises(ValueError, match="went back from 6 to 1"):
        settled_cost(lambda: None, lambda: next(values), window=1, sleep=lambda _: None)


def test_errors_of_the_operation_are_passed_on():
    system = System()

    def failing():
        raise KeyError("x")

    with pytest.raises(KeyError):
        system.cost(failing)


@pytest.mark.parametrize(
    "options",
    [
        {"window": 0},
        {"window": math.nan},
        {"slices": 0},
        {"quiet": 0},
        {"slices": 3, "quiet": 4},
        {"tolerance": -1},
    ],
)
def test_impossible_limits_are_refused(options):
    system = System()
    with pytest.raises(ValueError, match="window"):
        system.cost(system.operation(1), **options)


def test_with_a_real_clock():
    count = 0

    def run():
        nonlocal count
        count += 3

    result = settled_cost(run, lambda: count, window=0.02, slices=4)
    assert result.settled and result.cost == 3


def test_the_benchmark_finds_the_true_cost():
    operations = SUITE.datasets["small"]()
    call, settled = (variant.run(operations) for variant in SUITE.variants)
    assert SUITE.equivalent(call, settled)
    assert call.found < 0.5 * call.true and settled.found == pytest.approx(settled.true)
