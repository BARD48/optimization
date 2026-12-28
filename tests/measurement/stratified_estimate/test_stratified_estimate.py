import random

import pytest

from velopt.measurement import stratified_rate
from velopt.measurement.stratified_estimate import baseline
from velopt.measurement.stratified_estimate.example import pages


def test_strata_drawn_completely_give_the_exact_rate_without_doubt():
    strata = {"a": [True, False, False, False], "b": [True, True]}
    result = stratified_rate(strata, bool, per_stratum=100)
    assert result.rate == result.low == result.high == pytest.approx(0.5)
    assert result.measured == 6
    assert result.strata["a"].rate == 0.25 and result.strata["a"].weight == pytest.approx(2 / 3)


def test_the_weight_is_the_share_in_the_full_set_and_not_in_the_sample():
    strata = {"big": [False] * 9000, "rare": [True] * 1000}
    result = stratified_rate(strata, bool, per_stratum=50)
    assert result.rate == pytest.approx(0.1)
    assert result.low <= 0.1 <= result.high and result.low < result.high


def test_an_empty_stratum_weighs_nothing():
    result = stratified_rate({"a": [True, True], "none": []}, bool, per_stratum=2)
    assert result.rate == 1.0 and result.strata["none"].rate is None
    assert result.strata["none"].drawn == 0


def test_the_seed_names_the_cases_whatever_the_order_of_the_strata():
    strata = pages(5000)
    first = stratified_rate(strata, bool, per_stratum=30, seed=4)
    swapped = dict(reversed(list(strata.items())))
    again = stratified_rate(swapped, bool, per_stratum=30, seed=4)
    assert first.strata == again.strata
    seen: list[int] = []
    stratified_rate({"a": list(range(100))}, seen.append, per_stratum=10, seed=1)
    repeat: list[int] = []
    stratified_rate({"a": list(range(100))}, repeat.append, per_stratum=10, seed=1)
    assert seen == repeat and len(set(seen)) == 10


def test_one_number_per_stratum_may_be_given():
    result = stratified_rate(
        {"a": [True] * 100, "b": [False] * 100}, bool, per_stratum={"a": 3, "b": 7}
    )
    assert result.strata["a"].drawn == 3 and result.strata["b"].drawn == 7


def test_the_interval_covers_the_truth_about_as_often_as_it_says():
    pick = random.Random(7)
    strata = {
        "a": [pick.random() < 0.1 for _ in range(3000)],
        "b": [pick.random() < 0.5 for _ in range(200)],
        "c": [pick.random() < 0.3 for _ in range(800)],
    }
    truth = sum(map(sum, strata.values())) / 4000
    runs = [stratified_rate(strata, bool, per_stratum=60, seed=seed) for seed in range(600)]
    covered = sum(r.low <= truth <= r.high for r in runs) / len(runs)
    assert 0.92 <= covered <= 0.99
    assert sum(r.rate for r in runs) / len(runs) == pytest.approx(truth, abs=0.005)


def test_a_rare_kind_is_seen_far_more_often_than_in_a_uniform_sample():
    strata = pages(20_000)
    everything = strata["text"] + strata["scan"]
    seen = []
    baseline.uniform_rate(range(len(everything)), lambda n: seen.append(n) or False, sample=200)
    rare = sum(n >= len(strata["text"]) for n in seen)
    assert rare < 20 < stratified_rate(strata, bool, per_stratum=100).strata["scan"].drawn


@pytest.mark.parametrize(
    ("strata", "options"),
    [
        ({}, {"per_stratum": 2}),
        ({"a": []}, {"per_stratum": 2}),
        ({"a": [True]}, {"per_stratum": 1}),
        ({"a": [True]}, {"per_stratum": 2, "confidence": 1.0}),
    ],
)
def test_bad_input_is_refused(strata, options):
    with pytest.raises(ValueError):
        stratified_rate(strata, bool, **options)
