import math
import random

import pytest

from velopt.measurement.changed_only import compare_changed
from velopt.measurement.changed_only.baseline import compare_all
from velopt.measurement.changed_only.benchmark import SUITE


def length(case, output):
    return float(len(output))


def test_the_same_effect_as_scoring_everything():
    pick = random.Random(3)
    for _ in range(200):
        before = {n: "x" * pick.randrange(6) for n in range(pick.randrange(1, 40))}
        after = {
            n: "x" * pick.randrange(6) if pick.random() < 0.3 else v for n, v in before.items()
        }
        result = compare_changed(before, after, length)
        assert result.mean_difference == pytest.approx(compare_all(before, after, length))
        changed = {n for n in before if before[n] != after[n]}
        assert set(result.differences) == changed and result.changed == len(changed)
        assert result.better == sum(len(after[n]) > len(before[n]) for n in before)
        assert result.worse == sum(len(after[n]) < len(before[n]) for n in before)


def test_only_changed_outputs_are_scored():
    asked = []
    before = {"a": "1", "b": "2", "c": "3"}
    result = compare_changed(
        before, before | {"b": "22"}, lambda case, output: asked.append((case, output)) or 1.0
    )
    assert asked == [("b", "2"), ("b", "22")] and result.scorer_calls == 2
    assert result.share_changed == pytest.approx(1 / 3)


def test_noise_on_unchanged_outputs_does_not_count():
    pick = random.Random(1)
    same = dict.fromkeys(range(1000), "text")
    result = compare_changed(same, dict(same), lambda *_: pick.gauss(0, 100))
    assert result.mean_difference == 0 and result.scorer_calls == 0
    assert result.mean_when_changed is None and result.share_changed == 0
    assert compare_all(same, dict(same), lambda *_: pick.gauss(0, 100)) != 0


def test_zero_is_counted_for_the_unchanged_ones():
    before = dict.fromkeys(range(10), "")
    result = compare_changed(before, before | {3: "xxxxx"}, length)
    assert result.mean_difference == 0.5 and result.mean_when_changed == 5
    assert (result.better, result.worse, result.items) == (1, 0, 10)


def test_a_scorer_that_drifts_favours_no_side():
    calls = iter(range(10**6))
    before = dict.fromkeys(range(100), "old")
    result = compare_changed(before, dict.fromkeys(before, "new"), lambda *_: float(next(calls)))
    assert result.mean_difference == 0


def test_an_own_comparison():
    before, after = {"a": "Yes", "b": "no"}, {"a": "yes", "b": "yes"}
    result = compare_changed(
        before, after, length, same=lambda old, new: old.lower() == new.lower()
    )
    assert set(result.differences) == {"b"}


def test_nothing_to_compare():
    result = compare_changed({}, {}, length)
    assert result.items == 0 and result.mean_difference is None and result.share_changed is None


@pytest.mark.parametrize(
    ("before", "after"), [({"a": 1}, {}), ({}, {"a": 1}), ({"a": 1}, {"b": 1})]
)
def test_different_cases_are_refused(before, after):
    with pytest.raises(ValueError, match="only on one"):
        compare_changed(before, after, length)


@pytest.mark.parametrize("score", [math.nan, math.inf])
def test_scores_must_be_numbers(score):
    with pytest.raises(ValueError, match="'a'"):
        compare_changed({"a": 1}, {"a": 2}, lambda *_: score)


def test_errors_of_the_scorer_are_passed_on():
    def failing(case, output):
        raise ConnectionError("gone")

    with pytest.raises(ConnectionError):
        compare_changed({"a": 1}, {"a": 2}, failing)


def test_the_order_of_the_cases_does_not_matter():
    before, after = {"a": "1", "b": "2"}, {"b": "22", "a": "1"}
    assert compare_changed(before, after, length).differences == {"b": 1.0}


def test_the_benchmark_needs_fewer_scores_and_is_closer():
    versions = SUITE.datasets["small"]()
    everything, changed = (variant.run(versions) for variant in SUITE.variants)
    assert SUITE.equivalent(everything, changed)
    assert (everything.scorer_calls, changed.scorer_calls) == (2400, 200)
    assert changed.error < 0.5 * everything.error
