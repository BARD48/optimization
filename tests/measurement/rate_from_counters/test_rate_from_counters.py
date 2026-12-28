import math
import random

import pytest

from velopt.measurement.rate_from_counters import CounterRate, RateReading
from velopt.measurement.rate_from_counters.baseline import RateOfSum
from velopt.measurement.rate_from_counters.benchmark import simulate


@pytest.mark.parametrize("seed", range(20))
def test_random_restarts_lose_at_most_one_interval_each(seed):
    """Counts every event itself, and also what falls between a last reading and a restart."""
    rng = random.Random(seed)
    counters = {name: float(rng.randrange(10**6)) for name in "abcd"}
    since_reading = dict.fromkeys(counters, 0.0)
    rate = CounterRate()
    rate.update(counters, at=0)
    truth = lost = measured = at = 0.0
    resets = seen_resets = 0
    for _ in range(300):
        at += rng.choice([1, 2.5, 10])
        for name in counters:
            counted = float(rng.randrange(100))
            if rng.random() < 0.05:
                lost += since_reading[name]
                counters[name], since_reading[name] = 0.0, 0.0
                resets += 1
            counters[name] += counted
            since_reading[name] += counted
            truth += counted
        readings = {name: value for name, value in counters.items() if rng.random() > 0.1}
        for name in readings:
            since_reading[name] = 0.0
        result = rate.update(readings, at)
        measured += result.increase
        seen_resets += result.resets
    unread = sum(since_reading.values())
    hidden = truth - measured - lost - unread
    assert seen_resets <= resets
    # A restart is overlooked only if the new count has already passed the old one.
    assert hidden >= 0
    if seen_resets == resets:
        assert hidden == 0


def test_a_quiet_fleet_agrees_with_the_difference_of_the_sum():
    usual, rate = RateOfSum(), CounterRate()
    for number, tick in enumerate(simulate(200, trouble=0)):
        expected = usual.update(tick.readings, number * 10)
        result = rate.update(tick.readings, number * 10).per_second
        if number == 0:
            assert expected is result is None
        else:
            assert result == pytest.approx(expected) == pytest.approx(tick.truth / 10)


def test_the_first_reading_is_unknown_and_not_zero():
    rate = CounterRate()
    assert rate.update({"a": 7}, at=0) == RateReading(None, 0, replicas=0, new=1, resets=0)
    assert rate.update({"a": 7}, at=1) == RateReading(0, 0, replicas=1, new=0, resets=0)


def test_a_restart_counts_from_zero():
    rate = CounterRate()
    rate.update({"a": 1000, "b": 1000}, at=0)
    result = rate.update({"a": 40, "b": 1100}, at=10)
    assert result == RateReading(14, 140, replicas=2, new=0, resets=1)
    assert RateOfSum().update({"a": 1000}, at=0) is None


def test_a_new_replica_brings_no_peak():
    rate = CounterRate()
    rate.update({"a": 100}, at=0)
    assert rate.update({"a": 200, "b": 10**9}, at=10) == RateReading(10, 100, 1, 1, 0)
    assert rate.update({"a": 300, "b": 10**9 + 50}, at=20) == RateReading(15, 150, 2, 0, 0)


def test_a_missed_reading_is_spread_over_its_own_time():
    rate = CounterRate()
    rate.update({"a": 0, "b": 0}, at=0)
    assert rate.update({"a": 100}, at=10) == RateReading(10, 100, 1, 0, 0)
    assert rate.update({"a": 200, "b": 200}, at=20) == RateReading(20, 300, 2, 0, 0)
    assert rate.update({}, at=30) == RateReading(None, 0, 0, 0, 0)


def test_replicas_not_seen_for_long_are_forgotten():
    rate = CounterRate(forget_after=30)
    rate.update({"a": 100, "b": 100}, at=0)
    rate.update({"a": 100}, at=20)
    assert rate.update({"a": 100, "b": 400}, at=30).new == 0
    assert rate.update({"b": 400}, at=60) == RateReading(0, 0, 1, 0, 0)
    assert rate.update({"a": 900, "b": 400}, at=61) == RateReading(0, 0, 1, 1, 0)


def test_names_that_change_do_not_pile_up():
    rate = CounterRate(forget_after=5)
    for at in range(1000):
        rate.update({f"start-{at}": 1}, at=at)
    assert len(rate._last) <= 6


@pytest.mark.parametrize("at", [0, -1, math.nan, math.inf])
def test_the_time_has_to_advance(at):
    rate = CounterRate()
    rate.update({"a": 1}, at=0)
    with pytest.raises(ValueError, match="later"):
        rate.update({"a": 2}, at=at)
    assert rate.update({"a": 3}, at=1).increase == 2


@pytest.mark.parametrize("value", [-1, math.nan, math.inf])
def test_a_value_that_is_no_count_is_refused_and_changes_nothing(value):
    rate = CounterRate()
    rate.update({"a": 1, "b": 1}, at=0)
    with pytest.raises(ValueError, match="'b'"):
        rate.update({"a": 100, "b": value}, at=5)
    assert rate.update({"a": 3, "b": 1}, at=10) == RateReading(0.2, 2, 2, 0, 0)


@pytest.mark.parametrize("seconds", [0, -1, math.nan])
def test_forget_after_has_to_be_positive(seconds):
    with pytest.raises(ValueError, match="forget_after"):
        CounterRate(forget_after=seconds)


def test_the_difference_of_the_sum_goes_wrong():
    usual = RateOfSum()
    usual.update({"a": 1000, "b": 1000}, at=0)
    assert usual.update({"a": 40, "b": 1100}, at=10) == 0
    assert usual.update({"a": 140, "b": 1200, "c": 9000}, at=20) == 920
