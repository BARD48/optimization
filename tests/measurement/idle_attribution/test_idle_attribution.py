import math

import pytest

from velopt.measurement.idle_attribution import PeriodicProbe, attribute_idle
from velopt.measurement.idle_attribution.baseline import idle_total
from velopt.measurement.idle_attribution.benchmark import SUITE


class System:
    """Counters that grow by themselves in made-up time, and by what is asked."""

    def __init__(self, rates, uncounted=0.0):
        self.now, self.asked = 1000.0, 0.0
        self.rates, self.uncounted = rates, uncounted

    def sleep(self, seconds):
        self.now += seconds

    def read(self):
        return {name: rate * self.now for name, rate in self.rates.items()}

    def total(self):
        return sum(self.read().values()) + self.uncounted * self.now + self.asked

    def ask(self, cost):
        def run():
            self.asked += cost

        return run

    def attribute(self, **options):
        return attribute_idle(
            options.pop("read", self.read),
            options.pop("total", self.total),
            clock=lambda: self.now,
            sleep=self.sleep,
            **options,
        )


def test_each_owner_gets_its_share_and_the_rest_is_stated():
    system = System({"web": 0.3, "worker": 0.1, "asleep": 0.0}, uncounted=0.05)
    found = system.attribute(window=60)
    assert found.owners == pytest.approx({"web": 0.3, "worker": 0.1, "asleep": 0.0})
    assert found.total == pytest.approx(0.45) and found.unexplained == pytest.approx(0.05)
    assert found.seconds == 60 and found.resets == found.gone == () and found.probes == {}
    assert idle_total(system.total, clock=lambda: system.now, sleep=system.sleep) == pytest.approx(
        found.total
    )


def test_a_probe_is_priced_against_an_empty_one():
    system = System({"web": 0.3})
    found = system.attribute(
        probes={
            "check": PeriodicProbe(system.ask(2.5), every=10, owner="web"),
            "free": PeriodicProbe(system.ask(0.5), every=1, owner="web"),
        },
        empty=system.ask(0.5),
    )
    assert found.probes == pytest.approx({"check": 0.2, "free": 0.0})
    assert found.rest_of("web") == pytest.approx(0.1)
    # A part of an owner is not counted again.
    assert found.unexplained == pytest.approx(0, abs=1e-9)


def test_a_probe_without_an_owner_is_a_part_of_its_own():
    system = System({"web": 0.3}, uncounted=0.25)
    found = system.attribute(probes={"check": PeriodicProbe(system.ask(2), every=10)})
    assert found.unexplained == pytest.approx(0.05)
    assert found.rest_of("web") == pytest.approx(0.3)


def test_the_probes_do_not_change_the_window():
    calls = []
    system = System({"web": 0.3})
    system.attribute(
        window=60,
        repeats=7,
        probes={"check": PeriodicProbe(lambda: calls.append(system.now), every=1)},
        empty=lambda: calls.append(system.now),
    )
    assert calls == [1060.0] * 14


def test_a_counter_that_starts_over_is_named_and_not_negative():
    system = System({})
    readings = iter([{"web": 500.0, "db": 5.0}, {"web": 6.0, "db": 11.0}])
    totals = iter([0.0, 30.0])
    found = system.attribute(window=60, read=lambda: next(readings), total=lambda: next(totals))
    assert found.owners == pytest.approx({"web": 0.1, "db": 0.1})
    assert found.resets == ("web",) and found.unexplained == pytest.approx(0.3)


def test_owners_that_come_and_go():
    system = System({})
    readings = iter([{"old": 5.0, "web": 1.0}, {"new": 6.0, "web": 1.0}])
    totals = iter([0.0, 12.0])
    found = system.attribute(window=60, read=lambda: next(readings), total=lambda: next(totals))
    assert found.owners == pytest.approx({"new": 0.1, "web": 0.0})
    assert found.gone == ("old",) and found.unexplained == pytest.approx(0.1)


def test_overlapping_owners_show_as_a_negative_rest():
    system = System({"all": 0.3, "web": 0.2})
    found = system.attribute(total=lambda: 0.3 * system.now)
    assert found.unexplained == pytest.approx(-0.2)


def test_the_time_that_really_passed_counts():
    system = System({"web": 0.3})
    system.sleep = lambda seconds: setattr(system, "now", system.now + 2 * seconds)
    found = system.attribute(window=60)
    assert found.seconds == 120 and found.owners == pytest.approx({"web": 0.3})


def test_a_total_that_starts_over_is_refused():
    totals = iter([5.0, 1.0])
    with pytest.raises(ValueError, match="started over"):
        System({}).attribute(total=lambda: next(totals))


def test_an_unknown_owner_is_refused_before_anything_is_run():
    calls = []
    probe = PeriodicProbe(lambda: calls.append(1), every=1, owner="wbe")
    with pytest.raises(ValueError, match="owner wbe"):
        System({"web": 1.0}).attribute(probes={"check": probe})
    assert calls == []


@pytest.mark.parametrize(
    "options",
    [
        {"window": 0},
        {"window": math.nan},
        {"repeats": 0},
        {"probes": {"x": PeriodicProbe(lambda: None, every=0)}},
    ],
)
def test_impossible_arguments_are_refused(options):
    with pytest.raises(ValueError, match="window"):
        System({}).attribute(**options)


def test_errors_are_passed_on():
    def failing():
        raise ConnectionError("gone")

    with pytest.raises(ConnectionError):
        System({"web": 1.0}).attribute(probes={"check": PeriodicProbe(failing, every=1)})


def test_the_benchmark_prices_every_check():
    plans = SUITE.datasets["small"]()
    total, attributed = (variant.run(plans) for variant in SUITE.variants)
    assert SUITE.equivalent(total, attributed)
    assert attributed.named == len(plans) and 90 < attributed.explained_pct < 100
