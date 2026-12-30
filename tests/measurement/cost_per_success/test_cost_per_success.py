import random

import pytest

from velopt.measurement import cost_per_success as from_domain
from velopt.measurement.cost_per_success import (
    CounterReading,
    baseline,
    cost_per_success,
    idle_rate,
)


def readings(*rows):
    return [CounterReading(*row) for row in rows]


def test_only_increases_within_the_time_count():
    found = cost_per_success(readings((100, 500.0, 90), (160, 530.0, 105)))
    assert found.cost == 2.0 and found.used == 30.0 and found.successes == 15
    assert found.resets == 0 and found.reason == ""


def test_idle_use_is_taken_off():
    found = cost_per_success(readings((0, 0.0, 0), (60, 90.0, 30)), idle_per_second=0.5)
    assert found.idle == 30 and found.cost == 2.0


def test_the_idle_rate_comes_from_a_quiet_time():
    assert idle_rate(readings((0, 7.0, 3), (10, 9.0, 3), (20, 12.0, 3))) == 0.25
    assert idle_rate(readings((0, 7.0, 3), (10, 1.0, 0))) == 0.1  # restarted while quiet


def test_without_a_success_the_cost_is_undefined_and_not_zero():
    found = cost_per_success(readings((0, 0.0, 5), (60, 90.0, 5)))
    assert found.cost is None and found.reason == "nothing succeeded" and found.used == 90
    assert baseline.cost_per_request(90, 0) == 0


def test_less_than_idle_use_is_undefined_too():
    found = cost_per_success(readings((0, 0.0, 0), (60, 10.0, 5)), idle_per_second=1.0)
    assert found.cost is None and "idle rate" in found.reason
    exactly = cost_per_success(readings((0, 0.0, 0), (60, 60.0, 5)), idle_per_second=1.0)
    assert exactly.cost == 0.0


def test_a_restart_continues_the_count():
    found = cost_per_success(readings((0, 100.0, 50), (10, 110.0, 55), (20, 4.0, 2), (30, 8.0, 4)))
    assert found.used == 10 + 4 + 4 and found.successes == 5 + 2 + 2
    assert found.cost == 2.0 and found.resets == 1


def test_one_counter_may_start_over_without_the_other():
    found = cost_per_success(readings((0, 10.0, 10), (10, 20.0, 5)))
    assert found.successes == 5 and found.used == 10 and found.resets == 1


@pytest.mark.parametrize("seed", range(20))
def test_random_runs_with_restarts_find_the_known_cost(seed):
    pick = random.Random(seed)
    cost, idle = pick.uniform(0.01, 5), pick.uniform(0, 2)
    at, used, done, rows = 0.0, pick.uniform(0, 1000), pick.randint(0, 1000), []
    rows.append((at, used, done))
    for _ in range(100):
        if pick.random() < 0.1:
            used, done = 0.0, 0
        seconds, more = pick.uniform(1, 20), pick.randint(1, 50)
        at, used, done = at + seconds, used + more * cost + idle * seconds, done + more
        rows.append((at, used, done))
    found = cost_per_success(readings(*rows), idle_per_second=idle)
    # A restart is hidden when the first interval after it passes the old value, so the idle part
    # and the work of that interval are found smaller, by the same share for both counters.
    assert found.cost == pytest.approx(cost, rel=0.15)


@pytest.mark.parametrize(
    ("rows", "reason"),
    [([], "two readings"), ([(0, 1, 1)], "two readings"), ([(5, 1, 1), (5, 2, 2)], "order")],
)
def test_unusable_readings_are_refused(rows, reason):
    with pytest.raises(ValueError, match=reason):
        cost_per_success(readings(*rows))
    with pytest.raises(ValueError, match=reason):
        idle_rate(readings(*rows))


def test_a_negative_idle_rate_is_refused():
    with pytest.raises(ValueError, match="idle_per_second"):
        cost_per_success(readings((0, 0, 0), (1, 1, 1)), idle_per_second=-1)


def test_the_domain_offers_the_function_and_not_its_folder():
    assert from_domain is cost_per_success
