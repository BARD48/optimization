import pytest

from velopt.measurement.cpu_and_wall import (
    Timing,
    baseline,
    cpu_clock_step,
    loops_for,
    measure,
    optimized,
)
from velopt.measurement.cpu_and_wall.benchmark import spin, wait


class Clocks:
    """Stands in for the time module: a call moves the clocks by what it is said to cost."""

    def __init__(self, step=0.0, reading=0.0):
        self.wall = self.cpu = 100.0
        self.step, self.reading, self.calls = step, reading, 0

    def call(self, wall, cpu):
        def run():
            self.wall += wall
            self.cpu += cpu
            self.calls += 1

        return run

    def perf_counter(self):
        self.wall += self.reading
        self.cpu += self.reading
        return self.wall

    def process_time(self):
        return self.cpu - self.cpu % self.step if self.step else self.cpu

    def get_clock_info(self, name):
        return type("Info", (), {"resolution": 1e-7})()


@pytest.fixture
def clocks(monkeypatch):
    fake = Clocks()
    monkeypatch.setattr(optimized, "time", fake)
    return fake


def test_seconds_are_per_call_and_busy_is_their_ratio(clocks):
    timing = measure(clocks.call(0.010, 0.004), loops=50, step=0.001)
    assert timing.wall == pytest.approx(0.010) and timing.cpu == pytest.approx(0.004)
    assert timing.busy == pytest.approx(0.4) and timing.loops == 50 and clocks.calls == 50


def test_cpu_below_a_few_clock_steps_is_unknown_and_not_zero(clocks):
    timing = measure(clocks.call(0.001, 0.001), loops=3, step=0.016)
    assert timing.cpu is None and timing.busy is None
    assert timing.wall == pytest.approx(0.001)


def test_a_long_sample_without_cpu_is_a_finding(clocks):
    timing = measure(clocks.call(0.5, 0.0), loops=1, step=0.016)
    assert timing.cpu == 0 and timing.busy == 0


def test_the_step_is_observed_and_not_believed(monkeypatch):
    fake = Clocks(step=0.015625, reading=0.0005)
    monkeypatch.setattr(optimized, "time", fake)
    assert cpu_clock_step() == pytest.approx(0.015625)


def test_a_cpu_clock_that_never_moves_does_not_hang(monkeypatch):
    fake = Clocks(step=1e9, reading=0.0005)
    monkeypatch.setattr(optimized, "time", fake)
    assert cpu_clock_step() == pytest.approx(0.1)


@pytest.mark.parametrize("cost", [1e-6, 3.3e-5, 0.004, 0.5])
def test_the_loops_fill_the_wanted_sample(clocks, cost):
    loops = loops_for(clocks.call(cost, cost), 0.05)
    assert loops == max(1, round(0.05 / cost))
    assert clocks.calls <= 6 * loops + 1


def test_the_loops_are_limited_for_a_call_that_costs_nothing(clocks):
    assert loops_for(clocks.call(0, 0), 0.05, limit=1000) == 1000


def test_a_known_wait_has_little_cpu_and_known_computing_has_much():
    step = cpu_clock_step()
    waiting = measure(lambda: wait(21 * step + 0.05), step=step)
    computing = measure(lambda: spin(21 * step + 0.05), step=step)
    assert waiting.wall >= 0.05 and computing.wall >= 0.05
    assert waiting.busy < 0.3
    assert computing.busy > 2 * waiting.busy
    assert computing.cpu > 0


def test_an_exception_reaches_the_caller():
    with pytest.raises(ZeroDivisionError):
        measure(lambda: 1 / 0, step=0.001)


def test_wrong_arguments_are_refused():
    with pytest.raises(ValueError, match="loops"):
        measure(lambda: None, loops=0)
    for seconds in (0, -1):
        with pytest.raises(ValueError, match="target_seconds"):
            loops_for(lambda: None, seconds)


def test_busy_of_an_empty_reading_is_unknown():
    assert Timing(wall=0.0, cpu=0.0, loops=1).busy is None


def test_the_baseline_measures_the_same_call():
    assert baseline.measure(lambda: wait(0.05)) >= 0.05 - 0.016
