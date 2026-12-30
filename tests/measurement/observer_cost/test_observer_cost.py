import time

import pytest

from velopt.measurement.observer_cost import ObserverCost, baseline, measure_observer, optimized
from velopt.measurement.observer_cost.benchmark import SimulatedClock


@pytest.mark.parametrize("cost", [0.0, 1e-7, 3e-5, 2e-3])
@pytest.mark.parametrize("work", [2e-6, 1e-4, 0.05])
def test_a_known_cost_is_recovered(work, cost):
    clock = SimulatedClock()
    found = measure_observer(clock.costs(work), clock.costs(work + cost), clock=clock)
    assert found.cost == pytest.approx(cost, abs=1e-12)
    assert found.plain + found.probe == pytest.approx(work, abs=2e-7)
    assert found.clear is (cost > 0)


def test_the_empty_probe_is_taken_off_the_work(monkeypatch):
    clock = SimulatedClock()
    monkeypatch.setattr(optimized, "_nothing", clock.costs(5e-6))
    found = measure_observer(clock.costs(2e-5), clock.costs(3e-5), clock=clock)
    assert found.probe == pytest.approx(5.1e-6)
    assert found.plain == pytest.approx(1.5e-5) and found.cost == pytest.approx(1e-5)
    assert found.share == pytest.approx(2 / 3)


def test_a_machine_that_slows_down_does_not_hide_or_invent_a_cost():
    clock = SimulatedClock()

    def slowing(seconds):
        def run():
            clock.now += seconds * (1 + clock.now)

        return run

    equal = measure_observer(slowing(1e-3), slowing(1e-3), clock=clock)
    assert abs(equal.cost) < 2e-5 and not equal.clear
    clock.now = 0.0
    slower = measure_observer(slowing(1e-3), slowing(1.5e-3), clock=clock)
    assert slower.cost == pytest.approx(0.5e-3, rel=0.25) and slower.clear


def test_the_calls_take_turns_in_mirrored_order():
    clock, seen = SimulatedClock(), []

    def named(name):
        def run():
            seen.append(name)
            clock.now += 1.0

        return run

    measure_observer(named("plain"), named("observed"), rounds=3, clock=clock)
    assert seen == ["observed", *["plain", "observed", "observed", "plain"] * 3]


def test_cheap_calls_are_repeated_often_enough():
    clock, calls = SimulatedClock(), []
    cheap = clock.costs(1e-6)

    def observed():
        calls.append(1)
        cheap()

    measure_observer(cheap, observed, rounds=3, sample_seconds=0.001, clock=clock)
    assert 6 * 400 < len(calls) < 6 * 20_000


def test_work_that_is_too_small_has_no_share():
    assert ObserverCost(plain=0.0, cost=1.0, probe=1.0, clear=True).share is None
    assert ObserverCost(plain=-1e-9, cost=1.0, probe=1.0, clear=True).share is None


def test_a_real_and_large_cost_is_found():
    def spin(seconds):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            sum(range(10))

    found = measure_observer(lambda: spin(0.002), lambda: spin(0.006), rounds=5)
    assert 0.002 < found.cost < 0.02


def test_wrong_arguments_are_refused():
    def work():
        return 1

    with pytest.raises(ValueError, match="rounds"):
        measure_observer(work, lambda: 2, rounds=2)
    with pytest.raises(ValueError, match="sample"):
        measure_observer(work, lambda: 2, sample_seconds=0)
    with pytest.raises(ValueError, match="different"):
        measure_observer(work, work)


def test_an_exception_passes_through():
    with pytest.raises(ZeroDivisionError):
        measure_observer(lambda: 1, lambda: 1 / 0)


def test_the_baseline_reports_both_as_one_figure():
    clock = SimulatedClock()
    seen = baseline.measure(clock.costs(1e-3 + 1e-4), clock=clock)
    assert seen == pytest.approx(1.1e-3, rel=1e-3)
