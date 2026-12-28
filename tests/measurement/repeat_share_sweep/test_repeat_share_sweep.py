import math

import pytest

from velopt.measurement.repeat_share_sweep import repeat_trace, sweep
from velopt.measurement.repeat_share_sweep.baseline import one_workload
from velopt.measurement.repeat_share_sweep.benchmark import SUITE


def arms(compute=10.0, lookup=2.0, store=0.0):
    def without(trace):
        return compute * len(trace)

    def with_cache(trace):
        misses = len(set(trace))
        return lookup * len(trace) + (compute + store) * misses

    return without, with_cache


@pytest.mark.parametrize("count", [1, 2, 7, 100, 333])
@pytest.mark.parametrize("share", [0, 0.01, 0.1, 1 / 3, 0.5, 0.75])
def test_a_trace_holds_exactly_the_wanted_repeats(count, share):
    if round(count * share) > count - 1:
        with pytest.raises(ValueError, match="cannot repeat"):
            repeat_trace(count, share)
        return
    trace = repeat_trace(count, share, seed=3)
    assert len(trace) == count and len(trace) - len(set(trace)) == round(count * share)
    # New keys are numbered in order, so everything else is a repeat of an earlier one.
    assert list(dict.fromkeys(trace)) == list(range(len(set(trace))))


def test_the_seed_decides():
    assert repeat_trace(200, 0.5, seed=1) == repeat_trace(200, 0.5, seed=1)
    assert repeat_trace(200, 0.5, seed=1) != repeat_trace(200, 0.5, seed=2)


@pytest.mark.parametrize(("lookup", "store"), [(0.5, 0), (2, 1), (4, 3), (6, 0)])
def test_the_crossing_is_where_the_costs_are_equal(lookup, store):
    without, with_cache = arms(10, lookup, store)
    result = sweep(without, with_cache)
    assert result.crossing == pytest.approx((lookup + store) / (10 + store), abs=1e-9)
    assert result.points[0].ratio == pytest.approx((10 + lookup + store) / 10)
    assert [point.share for point in result.points] == [0, 0.05, 0.1, 0.2, 0.35, 0.5, 0.7, 0.9]


def test_a_cache_that_always_or_never_pays():
    without, free = arms(10, 0)
    assert sweep(without, lambda trace: free(trace) * 0.99).crossing == 0
    without, dear = arms(10, 9.5)
    assert sweep(without, dear).crossing is None
    assert sweep(without, without).crossing is None  # equal is not cheaper


def test_a_lucky_point_is_not_the_crossing():
    without, with_cache = arms(10, 3)

    def lucky(trace):
        share = 1 - len(set(trace)) / len(trace)
        return with_cache(trace) * (0.5 if share == 0.1 else 1)

    assert sweep(without, lucky).crossing == pytest.approx(0.3)


def test_both_arms_get_the_same_traces_in_changing_order():
    calls = []

    def arm(name):
        return lambda trace: calls.append((name, tuple(trace))) or 1.0

    sweep(arm("plain"), arm("cached"), shares=(0, 0.5), rounds=4, count=20)
    names = [name for name, _ in calls]
    assert names == ["plain", "cached", "cached", "plain"] * 4
    for first, second in zip(calls[::2], calls[1::2], strict=True):
        assert first[1] == second[1]
    assert len({trace for _, trace in calls if len(set(trace)) == 10}) == 4  # one for each round


def test_one_odd_round_does_not_decide():
    without, with_cache = arms(10, 3)
    turns = iter(range(10**6))
    result = sweep(without, lambda t: with_cache(t) * (50 if next(turns) % 5 == 0 else 1), rounds=5)
    assert result.crossing == pytest.approx(0.3)


@pytest.mark.parametrize("shares", [(), (0,), (0.1, 0.2), (0, 0.2, 0.2), (0, 0.3, 0.1)])
def test_shares_must_start_at_zero_and_rise(shares):
    with pytest.raises(ValueError, match="shares"):
        sweep(*arms(), shares=shares)


@pytest.mark.parametrize("cost", [0, -1, math.nan])
def test_a_cost_must_be_above_zero(cost):
    with pytest.raises(ValueError, match="above zero"):
        sweep(lambda trace: 1, lambda trace: cost)


def test_other_impossible_arguments():
    with pytest.raises(ValueError, match="rounds"):
        sweep(*arms(), rounds=0)
    for share in (-0.1, 1.0, math.nan):
        with pytest.raises(ValueError, match="repeat"):
            repeat_trace(10, share)


def test_errors_of_an_arm_are_passed_on():
    def failing(trace):
        raise KeyError("x")

    with pytest.raises(KeyError):
        sweep(failing, failing)


def test_one_workload_hides_the_overhead():
    without, with_cache = arms(10, 3)
    assert one_workload(without, with_cache) == pytest.approx(0.8)
    assert one_workload(without, with_cache, share=0) == pytest.approx(1.3)
    proposals = SUITE.datasets["small"]()
    one, swept = (variant.run(proposals) for variant in SUITE.variants)
    assert SUITE.equivalent(one, swept)
    assert one.wrong > 0 and swept.wrong == 0
