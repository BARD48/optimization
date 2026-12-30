import math
import random
import statistics
import sys

import pytest

from velopt.memory.bounded_stream_stats import RunningStats
from velopt.memory.bounded_stream_stats.baseline import summarise


def numbers(kind, count=300, seed=1):
    pick = random.Random(seed)
    return {
        "normal": lambda: [pick.gauss(0, 1) for _ in range(count)],
        "large and close": lambda: [1e9 + pick.random() for _ in range(count)],
        "mixed sizes": lambda: [
            pick.choice((-1, 1)) * 10 ** pick.uniform(-6, 6) for _ in range(count)
        ],
        "whole": lambda: [pick.randrange(-5, 5) for _ in range(count)],
        "constant": lambda: [0.1] * count,
    }[kind]()


KINDS = ["normal", "large and close", "mixed sizes", "whole", "constant"]


def assert_same(stats, values, top):
    assert stats.count == len(values)
    assert math.isclose(stats.mean, statistics.fmean(values), rel_tol=1e-9, abs_tol=1e-9)
    if len(values) > 1:
        expected = statistics.variance(values)
        assert math.isclose(stats.variance, expected, rel_tol=1e-6, abs_tol=1e-12)
        assert math.isclose(stats.deviation, math.sqrt(expected), rel_tol=1e-6, abs_tol=1e-9)
    assert stats.minimum == min(values) and stats.maximum == max(values)
    assert stats.largest() == sorted(values, reverse=True)[:top]


@pytest.mark.parametrize("top", [0, 1, 7, 1000])
@pytest.mark.parametrize("kind", KINDS)
def test_it_agrees_with_the_statistics_module(kind, top):
    values = numbers(kind)
    assert_same(RunningStats(iter(values), top=top), values, top)
    for exact in (True, False):
        listed = summarise(values, top, exact=exact)
        assert listed.variance == pytest.approx(statistics.variance(values), rel=1e-6, abs=1e-12)


@pytest.mark.parametrize("kind", KINDS)
def test_merging_at_any_split_is_like_seeing_everything(kind):
    values = numbers(kind, 40)
    for split in range(len(values) + 1):
        left, right = RunningStats(values[:split], top=5), RunningStats(values[split:], top=5)
        assert_same(left.merge(right), values, 5)
        assert_same(right.merge(left), values, 5)
        assert left.count == split and right.count == len(values) - split


def test_a_merged_summary_goes_on_counting():
    values = numbers("normal", 90)
    parts = [RunningStats(values[start : start + 20], top=4) for start in range(0, 80, 20)]
    whole = RunningStats(top=4)
    for part in parts:
        whole = whole.merge(part)
    whole.extend(values[80:])
    assert_same(whole, values, 4)


def test_nothing_has_no_mean():
    for stats in (RunningStats(top=3), RunningStats().merge(RunningStats())):
        assert stats.count == 0 and stats.largest() == []
        assert stats.mean is stats.variance is stats.deviation is None
        assert stats.minimum is stats.maximum is None
    assert summarise([]).mean is None


def test_one_value_has_a_mean_but_no_variance():
    stats = RunningStats([4.5], top=2)
    assert (stats.mean, stats.minimum, stats.maximum) == (4.5, 4.5, 4.5)
    assert stats.variance is None and stats.deviation is None and stats.largest() == [4.5]


def test_ties_among_the_largest_are_kept():
    assert RunningStats([3, 5, 5, 1, 5, 4], top=4).largest() == [5, 5, 5, 4]


def test_merge_keeps_the_top_both_sides_can_answer_for():
    small, large = RunningStats([9, 8, 7], top=1), RunningStats([1, 2, 3], top=3)
    assert small.merge(large).largest() == [9] and large.merge(small).largest() == [9]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_a_value_that_is_no_number_is_refused_and_changes_nothing(bad):
    stats = RunningStats([1.0, 2.0], top=2)
    with pytest.raises(ValueError, match="value 3"):
        stats.add(bad)
    assert_same(stats, [1.0, 2.0], 2)
    with pytest.raises(ValueError, match="value 4"):
        stats.extend([3.0, bad, 4.0])
    assert_same(stats, [1.0, 2.0, 3.0], 2)


def test_the_size_does_not_grow_with_the_stream():
    def size(stats):
        return sys.getsizeof(stats._largest) + len(stats._largest)

    assert size(RunningStats(range(100), top=8)) == size(RunningStats(range(20_000), top=8))


def test_a_negative_top_is_refused():
    with pytest.raises(ValueError, match="top"):
        RunningStats(top=-1)
