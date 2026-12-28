import math

import pytest

from velopt.measurement.tightened_limit_probe import margin_probe
from velopt.measurement.tightened_limit_probe.baseline import longest_seen, looks_safe
from velopt.measurement.tightened_limit_probe.benchmark import SUITE, Worker


class Guarded:
    """A system in made-up time that counts silences above the limit it was given."""

    def __init__(self, silences, *, in_force=True, violation=2.0):
        self.now = 100.0
        self.silences, self.in_force, self.violation = silences, in_force, violation
        self.limits = []

    def _live(self, silences, limit):
        self.limits.append(limit)
        self.now += sum(silences)
        return sum(silence > limit for silence in silences) if self.in_force else 0

    def probe(self, **options):
        return margin_probe(
            lambda limit: self._live(self.silences, limit),
            lambda limit: self._live([limit * self.violation], limit),
            **{"planned": 60.0, "clock": lambda: self.now, **options},
        )


def test_no_firing_and_one_forced_firing_prove_the_margin():
    system = Guarded([1.0, 5.9] * 50)
    verdict = system.probe()
    assert verdict.proven is True and verdict.tightened == 6.0
    assert (verdict.fired, verdict.forced, verdict.seconds) == (0, 1, pytest.approx(345))
    assert system.limits == [6.0, 6.0]


def test_one_long_silence_is_enough_against_the_margin():
    verdict = Guarded([1.0] * 100 + [6.1]).probe()
    assert verdict.proven is False and verdict.fired == 1
    assert Guarded([1.0] * 200 + [6.1]).probe(factor=5).proven is True


def test_a_limit_that_cannot_fire_proves_nothing():
    verdict = Guarded([50.0] * 100, in_force=False).probe()
    assert verdict.proven is None and "not in force" in verdict.reason


def test_a_violation_that_was_none_proves_nothing():
    verdict = Guarded([1.0] * 100, violation=0.5).probe()
    assert verdict.proven is None and "the violation took 3 s" in verdict.reason


def test_a_short_load_proves_nothing_good_but_a_firing_counts():
    assert Guarded([1.0] * 59).probe().proven is None
    assert Guarded([1.0] * 60).probe().proven is True
    assert Guarded([1.0] * 5).probe(min_seconds=5).proven is True
    assert Guarded([7.0]).probe().proven is False


def test_both_parts_always_run():
    system = Guarded([7.0])
    system.probe()
    assert len(system.limits) == 2


def test_errors_are_passed_on():
    def failing(limit):
        raise ConnectionError("gone")

    with pytest.raises(ConnectionError):
        margin_probe(failing, lambda limit: 1, planned=1)
    with pytest.raises(ConnectionError):
        margin_probe(lambda limit: 0, failing, planned=1)
    with pytest.raises(ValueError, match="less than zero"):
        margin_probe(lambda limit: -1, lambda limit: 1, planned=1)


@pytest.mark.parametrize(
    "options", [{"planned": 0}, {"planned": math.nan}, {"factor": 1}, {"factor": 0.5}]
)
def test_impossible_limits_are_refused(options):
    with pytest.raises(ValueError, match="planned"):
        Guarded([1.0]).probe(**options)


def test_looks_miss_the_long_silence():
    worker = Worker([1.0] * 100 + [30.0] + [1.0] * 100)
    seen = longest_seen(worker.age, samples=4, every=50, sleep=worker.sleep)
    assert seen <= 1 and looks_safe(seen, 60)
    exact = Worker([1.0] * 100 + [30.0] + [1.0] * 100)
    assert longest_seen(exact.age, samples=228, every=1, sleep=exact.sleep) >= 29


def test_the_benchmark_counts_unsafe_limits():
    workers = SUITE.datasets["small"]()
    sampled, probed = (variant.run(workers) for variant in SUITE.variants)
    assert SUITE.equivalent(sampled, probed) and probed.safe_called_safe == 10
    assert sampled.unsafe_called_safe > 0 and probed.unsafe_called_safe == 0
