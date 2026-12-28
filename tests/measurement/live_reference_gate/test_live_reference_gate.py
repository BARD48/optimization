import math
import random

import pytest

from velopt.measurement.live_reference_gate import gate_against_reference
from velopt.measurement.live_reference_gate.baseline import gate_against_floor
from velopt.measurement.live_reference_gate.benchmark import SUITE
from velopt.measurement.live_reference_gate.optimized import _t_quantile


def noisy(score, noise, pick):
    return lambda: score + pick.gauss(0, noise)


def share(verdict, sessions, *, loss, noise=0.01, seed=1, **options):
    """How often a session with this true loss gets this verdict."""
    pick, found = random.Random(seed), 0
    for _ in range(sessions):
        level = pick.uniform(0.2, 0.9)  # another level in every session
        result = gate_against_reference(
            noisy(level, noise, pick), noisy(level - loss, noise, pick), **options
        )
        found += result.verdict == verdict
    return found / sessions


@pytest.mark.parametrize("false_alarm", [0.01, 0.05, 0.2])
@pytest.mark.parametrize("rounds", [6, 12])
def test_false_alarms_stay_at_the_stated_share(false_alarm, rounds):
    sessions = 3000
    found = share("fail", sessions, loss=0, must_see=0.05, false_alarm=false_alarm, rounds=rounds)
    chance = 3 * math.sqrt(false_alarm * (1 - false_alarm) / sessions)
    assert found <= false_alarm + chance


def test_a_loss_that_must_be_seen_hardly_ever_passes():
    # Right at the edge: the noise allows a verdict in about half of the sessions.
    passed = share("pass", 3000, loss=0.0125, must_see=0.0125, false_alarm=0.05)
    assert passed <= 0.05
    assert share("fail", 500, loss=0.03, must_see=0.02) == 1


def test_a_candidate_that_is_no_worse_passes():
    assert share("pass", 500, loss=0, must_see=0.05, false_alarm=0.001) == 1
    assert share("pass", 500, loss=-0.05, must_see=0.05) == 1


def test_too_much_noise_is_undecided():
    pick = random.Random(2)
    result = gate_against_reference(noisy(0.8, 0.1, pick), noisy(0.8, 0.1, pick), must_see=0.01)
    assert result.verdict == "undecided" and "too noisy" in result.reason
    assert result.detectable == 2 * result.tolerance > 0.01


def test_a_clear_loss_fails_also_when_small_ones_could_hide():
    pick = random.Random(2)
    result = gate_against_reference(noisy(0.8, 0.02, pick), noisy(0.4, 0.02, pick), must_see=0.001)
    assert result.verdict == "fail" and result.loss == pytest.approx(0.4, abs=0.03)


def test_drift_during_the_session_is_no_loss():
    calls = iter(range(10**6))
    result = gate_against_reference(
        lambda: 0.9 - 0.001 * next(calls), lambda: 0.9 - 0.001 * next(calls), must_see=0.02
    )
    assert result.verdict == "pass" and result.loss == pytest.approx(0, abs=1e-12)


def test_without_noise_any_loss_counts_and_rounding_does_not():
    same = gate_against_reference(lambda: 0.1 + 0.2, lambda: 0.3, must_see=0.01)
    assert same.verdict == "pass" and same.loss != 0
    assert gate_against_reference(lambda: 0.3, lambda: 0.299, must_see=0.01).verdict == "fail"
    assert gate_against_reference(lambda: 0.0, lambda: 0.0, must_see=0.01).verdict == "pass"


def test_costs_are_better_when_lower():
    options = {"must_see": 1.0, "higher_is_better": False}
    assert gate_against_reference(lambda: 10.0, lambda: 12.0, **options).verdict == "fail"
    better = gate_against_reference(lambda: 10.0, lambda: 8.0, **options)
    assert better.verdict == "pass" and better.loss == -2 and better.level == 10


def test_the_reference_runs_twice_a_round_in_changing_order():
    order = []
    gate_against_reference(
        lambda: order.append("r") or 1.0, lambda: order.append("c") or 1.0, must_see=1, rounds=6
    )
    assert "".join(order) == "rcrcrrrrc" * 2


@pytest.mark.parametrize("score", [math.nan, math.inf])
def test_a_score_that_is_no_number_is_undecided(score):
    scores = iter([1.0] * 5 + [score] * 100)
    result = gate_against_reference(lambda: 1.0, lambda: next(scores), must_see=0.1)
    assert result.verdict == "undecided" and "finite" in result.reason


def test_errors_are_passed_on():
    def failing():
        raise ConnectionError("gone")

    with pytest.raises(ConnectionError):
        gate_against_reference(lambda: 1.0, failing, must_see=0.1)


@pytest.mark.parametrize(
    "options",
    [
        {"rounds": 5},
        {"must_see": 0},
        {"must_see": math.nan},
        {"false_alarm": 0},
        {"false_alarm": 0.5},
    ],
)
def test_impossible_arguments_are_refused(options):
    with pytest.raises(ValueError, match="must be"):
        gate_against_reference(lambda: 1.0, lambda: 1.0, **{"must_see": 0.1, **options})


@pytest.mark.parametrize(
    ("probability", "freedom", "value"),
    [(0.95, 6, 1.943), (0.99, 6, 3.143), (0.95, 12, 1.782), (0.99, 12, 2.681), (0.95, 30, 1.697)],
)
def test_the_quantiles_of_the_table(probability, freedom, value):
    assert _t_quantile(probability, freedom) == pytest.approx(value, rel=0.006)


def test_a_stored_floor_is_wrong_once_the_level_has_moved():
    assert gate_against_floor(lambda: 0.85, floor=0.82) == "pass"
    assert gate_against_floor(lambda: 0.79, floor=0.82) == "fail"
    sessions = SUITE.datasets["small"]()
    floor, live = (variant.run(sessions) for variant in SUITE.variants)
    assert SUITE.equivalent(floor, live) and {"pass", "fail"} == set(live.as_on_the_first_day)
    assert floor.wrong > 0 and live.wrong == 0
