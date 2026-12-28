import math
import random

import pytest

from velopt.measurement.unchanged_control import ControlledWindow, adjusted_ratio
from velopt.measurement.unchanged_control.baseline import raw_ratio
from velopt.measurement.unchanged_control.benchmark import SUITE


def arm(factor, speeds, seed, noise=0.01):
    pick = random.Random(seed)
    return [
        ControlledWindow(
            50 * factor * speed * pick.uniform(1 - noise, 1 + noise),
            7 * speed * pick.uniform(1 - noise, 1 + noise),
        )
        for speed in speeds
    ]


@pytest.mark.parametrize("effect", [0.7, 1.0, 1.3])
@pytest.mark.parametrize("drift", [0.6, 1.0, 1.5])
def test_drift_between_the_arms_is_removed(effect, drift):
    before, after = arm(1, [1.0] * 9, 1), arm(effect, [drift] * 9, 2)
    result = adjusted_ratio(before, after)
    assert result.ratio == pytest.approx(effect, rel=0.03)
    assert result.drift == pytest.approx(drift, rel=0.03)
    assert result.raw == raw_ratio(before, after) == pytest.approx(effect * drift, rel=0.03)
    assert (result.used, result.void, result.reason) == (18, 0, "")


def test_drift_within_an_arm_is_removed():
    slope = [1 + n / 10 for n in range(20)]
    result = adjusted_ratio(arm(1, slope[:10], 3), arm(0.8, slope[10:], 4))
    assert result.ratio == pytest.approx(0.8, rel=0.03)
    assert result.raw > 1.1  # looks slower, is faster


def test_on_a_steady_machine_both_ways_agree():
    before, after = arm(1, [1.0] * 9, 5, noise=0), arm(1.2, [1.0] * 9, 6, noise=0)
    assert adjusted_ratio(before, after).ratio == pytest.approx(raw_ratio(before, after))


@pytest.mark.parametrize("control", [None, math.nan, math.inf, 0.0, -1.0])
def test_without_a_control_there_is_no_verdict(control):
    before = arm(1, [1.0] * 5, 1)
    after = [ControlledWindow(10.0, control)] * 5
    result = adjusted_ratio(before, after)
    assert result.ratio is None and result.drift is None
    assert "5 without a control" in result.reason
    assert adjusted_ratio(after, before).ratio is None
    assert adjusted_ratio(after, after).ratio is None


def test_a_few_missing_controls_cost_only_their_windows():
    before, after = arm(1, [1.0] * 6, 1), arm(2, [1.0] * 6, 2)
    result = adjusted_ratio(before, [*after, ControlledWindow(9999.0, None)])
    assert result.ratio == pytest.approx(2, rel=0.03)
    assert (result.used, result.void) == (12, 1)


def test_windows_in_which_the_control_moved_can_be_left_out():
    calm = [1.0] * 8
    before, after = arm(1, [*calm, 3.0], 1), arm(1, [*calm, 0.2], 2)
    result = adjusted_ratio(before, after, max_shift=0.1)
    assert (result.used, result.void) == (16, 2)
    assert result.ratio == pytest.approx(1, rel=0.03)


def test_when_the_control_moved_for_good_strict_windows_leave_no_verdict():
    result = adjusted_ratio(arm(1, [1.0] * 6, 1), arm(1, [1.6] * 6, 2), max_shift=0.05)
    assert result.ratio is None and "in which it moved" in result.reason
    assert result.raw == pytest.approx(1.6, rel=0.03)


def test_too_few_windows_give_no_verdict():
    window = ControlledWindow(1.0, 1.0)
    assert adjusted_ratio([], []).ratio is None
    assert adjusted_ratio([], []).raw is None
    assert adjusted_ratio([window] * 3, [window] * 2).ratio is None
    assert adjusted_ratio([window], [window], min_windows=1).ratio == 1


@pytest.mark.parametrize("cost", [0.0, -1.0, math.nan, math.inf])
def test_impossible_costs_are_refused(cost):
    good, bad = [ControlledWindow(1.0, 1.0)] * 3, [ControlledWindow(cost, 1.0)] * 3
    with pytest.raises(ValueError, match="costs"):
        adjusted_ratio(good, bad)


@pytest.mark.parametrize("limits", [{"min_windows": 0}, {"max_shift": 0}, {"max_shift": -0.1}])
def test_impossible_limits_are_refused(limits):
    good = [ControlledWindow(1.0, 1.0)] * 3
    with pytest.raises(ValueError, match="min_windows"):
        adjusted_ratio(good, good, **limits)


def test_the_benchmark_shows_wrong_verdicts_only_without_a_control():
    trials = SUITE.datasets["small"]()
    raw, adjusted = (variant.run(trials) for variant in SUITE.variants)
    assert SUITE.equivalent(raw, adjusted)
    assert raw.wrong_while_drifting > 0 and adjusted.wrong_while_drifting == 0
