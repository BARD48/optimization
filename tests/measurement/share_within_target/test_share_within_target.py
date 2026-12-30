import math
import random
from statistics import NormalDist

import pytest

from velopt.measurement.share_within_target import share_within
from velopt.measurement.share_within_target.baseline import (
    percentile_of_successes,
    share_of_successes,
)
from velopt.measurement.share_within_target.benchmark import SUITE


def of(within, total, **options):
    return share_within([0.5] * within + [2.0] * (total - within), 1.0, **options)


@pytest.mark.parametrize("seed", range(6))
def test_every_request_is_in_the_denominator(seed):
    pick = random.Random(seed)
    seconds = [pick.choice((None, pick.uniform(0, 3), 1.0, 0.0)) for _ in range(200)]
    result = share_within(iter(seconds), 1.0)
    assert result.total == 200 and result.failed == seconds.count(None)
    assert result.within == sum(value is not None and value <= 1.0 for value in seconds)
    assert result.share == result.within / 200
    assert 0 <= result.low <= result.share <= result.high <= 1


def test_a_failed_request_never_improves_the_share():
    seconds = [0.3, 0.8, 1.7, 2.9, 0.4]
    before = share_within(seconds, 1.0)
    for number, value in enumerate(seconds):
        failed = [*seconds[:number], None, *seconds[number + 1 :]]
        after = share_within(failed, 1.0)
        assert after.total == before.total and after.failed == 1
        assert after.within == before.within - (value <= 1)
        assert after.share <= before.share
    cut = [value if value < 2 else None for value in seconds]
    assert share_of_successes(cut, 1.0).share > share_of_successes(seconds, 1.0).share
    assert percentile_of_successes(cut, 0.95) < percentile_of_successes(seconds, 0.95)


def test_the_target_itself_is_within():
    result = share_within([1.0, math.nextafter(1.0, 2)], 1.0)
    assert (result.within, result.total) == (1, 2)


@pytest.mark.parametrize("confidence", [0.8, 0.95, 0.99])
def test_the_interval_solves_its_equation(confidence):
    """At each end the observed share lies exactly z standard deviations away."""
    z = NormalDist().inv_cdf((1 + confidence) / 2)
    for within, total in [(1, 3), (5, 10), (97, 100), (1, 1000), (999, 1000)]:
        result = of(within, total, confidence=confidence)
        for end in (result.low, result.high):
            away = abs(within / total - end)
            assert away == pytest.approx(z * math.sqrt(end * (1 - end) / total))
        assert result.low < result.share < result.high


def test_known_values():
    """10 of 10 and 8 of 10 at 95 %, as printed in tables of the score interval."""
    assert (of(10, 10).low, of(10, 10).high) == (pytest.approx(0.7225, abs=1e-4), 1.0)
    assert of(8, 10).low == pytest.approx(0.4902, abs=1e-4)
    assert of(8, 10).high == pytest.approx(0.9433, abs=1e-4)


def test_the_ends_are_exact_for_none_and_all():
    for total in (1, 2, 7, 1000):
        nothing, everything = of(0, total), of(total, total)
        assert (nothing.low, everything.high) == (0.0, 1.0)
        assert 0 < nothing.high < 1 and 0 < everything.low < 1
        assert nothing.high == pytest.approx(1 - everything.low)


def test_the_interval_holds_about_as_often_as_it_says():
    pick, truth, held = random.Random(5), 0.9, 0
    for _ in range(1000):
        result = of(sum(pick.random() < truth for _ in range(60)), 60)
        held += result.low <= truth <= result.high
    assert 920 <= held <= 985


def test_a_goal_is_only_judged_when_the_figures_can_tell():
    assert of(999, 1000).meets(0.95) is True
    assert of(900, 1000).meets(0.95) is False
    assert of(19, 20).meets(0.95) is None


def test_no_requests_have_no_share_but_failed_ones_do():
    assert share_within([], 1.0) is None
    result = share_within([None, math.inf], 1.0)
    assert (result.share, result.failed, result.total) == (0.0, 2, 2)


@pytest.mark.parametrize("wrong", [-0.1, float("nan"), -math.inf])
def test_impossible_durations_are_refused(wrong):
    with pytest.raises(ValueError, match="cannot be"):
        share_within([0.5, wrong], 1.0)


def test_wrong_arguments_are_refused():
    for target in (0, -1, math.inf, float("nan")):
        with pytest.raises(ValueError, match="target"):
            share_within([1], target)
    for confidence in (0, 1, 95):
        with pytest.raises(ValueError, match="confidence"):
            share_within([1], 1.0, confidence=confidence)


def test_only_the_share_of_all_is_the_same_when_slow_requests_fail():
    load = SUITE.datasets["small"]()
    usual, honest = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, honest)
    assert usual.limited.share > usual.patient.share
    assert honest.limited.share == honest.patient.share
