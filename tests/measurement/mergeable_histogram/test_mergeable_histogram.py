import json
import math
import random

import pytest

from velopt.measurement.mergeable_histogram import Histogram, baseline

SHARES = (0, 0.001, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 0.999, 1)


def filled(values, **options):
    made = Histogram(**options)
    for value in values:
        made.add(value)
    return made


def data(kind, seed, count=2000):
    pick = random.Random(seed)
    return {
        "lognormal": lambda: [pick.lognormvariate(-3, 1.5) for _ in range(count)],
        "wide": lambda: [10 ** pick.uniform(-5.9, 4.9) for _ in range(count)],
        "few values": lambda: [pick.choice((0.001, 0.0010001, 5.0)) for _ in range(count)],
        "two ends": lambda: [pick.choice((2e-6, 9e4)) for _ in range(count)],
    }[kind]()


@pytest.mark.parametrize("error", [0.001, 0.01, 0.2])
@pytest.mark.parametrize("kind", ["lognormal", "wide", "few values", "two ends"])
def test_every_quantile_keeps_the_promised_error(kind, error):
    for seed in range(3):
        values = data(kind, seed)
        histogram = filled(values, error=error)
        for share in SHARES:
            truth = baseline.percentile(values, share)
            assert abs(histogram.quantile(share) - truth) <= error * truth * (1 + 1e-9)


@pytest.mark.parametrize("error", [0.003, 0.05])
def test_the_bounds_of_the_buckets_keep_it_too(error):
    growth = (1 + error) / (1 - error)
    for power in range(0, 200, 7):
        for nudge in (1 - 1e-15, 1.0, 1 + 1e-15):
            value = 1e-6 * growth**power * nudge
            histogram = filled([value, 1e-6, 1e4], error=error)
            assert histogram.quantile(0.6) == pytest.approx(value, rel=error * (1 + 1e-6))


def test_merged_histograms_equal_one_of_all_the_data():
    pick = random.Random(7)
    parts = [data("wide", seed, pick.randint(0, 500)) for seed in range(12)]
    together = filled([value for part in parts for value in part])
    merged = Histogram()
    merged.merge(*(filled(part) for part in parts))
    left, right = merged.as_dict(), together.as_dict()
    assert left.pop("total") == pytest.approx(right.pop("total"))
    assert left == right and merged.count == together.count
    assert [merged.quantile(s) for s in SHARES] == [together.quantile(s) for s in SHARES]


def test_merging_an_empty_one_changes_nothing():
    histogram = filled([1.0, 2.0])
    before = histogram.as_dict()
    histogram.merge(Histogram())
    histogram.merge()
    assert histogram.as_dict() == before
    empty = Histogram()
    empty.merge(histogram)
    assert empty.as_dict() == before


def test_other_buckets_are_refused_and_nothing_is_changed():
    histogram = filled([1.0])
    before = histogram.as_dict()
    for other in (Histogram(error=0.02), Histogram(lowest=1e-5), Histogram(highest=10)):
        with pytest.raises(ValueError, match="cannot be merged"):
            histogram.merge(filled([3.0]), other)
    assert histogram.as_dict() == before


def test_values_outside_of_the_range_are_counted():
    histogram = filled([0.0, 0.0005, 5.0, 700.0, 900.0], lowest=0.001, highest=100.0)
    assert histogram.count == 5
    assert histogram.quantile(0) <= 0.001 and histogram.quantile(0.4) <= 0.001
    assert histogram.quantile(0.6) == pytest.approx(5.0, rel=0.01)
    assert histogram.quantile(1) == 900.0
    assert (histogram.minimum, histogram.maximum) == (0.0, 900.0)


def test_one_value_is_answered_exactly():
    histogram = filled([0.1234])
    assert [histogram.quantile(share) for share in SHARES] == [0.1234] * len(SHARES)
    assert histogram.mean == 0.1234


def test_an_empty_one_has_no_answer():
    histogram = Histogram()
    assert histogram.quantile(0.5) is None and histogram.mean is None
    assert histogram.minimum is None and histogram.maximum is None


def test_a_repeated_value_can_be_added_at_once():
    histogram = Histogram()
    histogram.add(2.0, times=1000)
    histogram.add(3.0, times=0)
    assert histogram.as_dict() == filled([2.0] * 1000).as_dict()


def test_it_survives_json():
    histogram = filled(data("lognormal", 3))
    again = Histogram.from_dict(json.loads(json.dumps(histogram.as_dict())))
    assert again.as_dict() == histogram.as_dict()
    assert again.quantile(0.95) == histogram.quantile(0.95) and again.count == histogram.count
    broken = {**histogram.as_dict(), "counts": {"99999999": 1}}
    with pytest.raises(ValueError, match="no bucket"):
        Histogram.from_dict(broken)


def test_its_size_does_not_depend_on_the_data():
    small, large = filled([1.0]), filled(data("wide", 1, 20_000))
    assert len(small._counts) == len(large._counts) < 2000


@pytest.mark.parametrize("value", [-1e-9, math.inf, -math.inf, math.nan])
def test_values_without_a_bucket_are_refused(value):
    histogram = Histogram()
    with pytest.raises(ValueError, match="finite"):
        histogram.add(value)
    assert histogram.count == 0


@pytest.mark.parametrize(
    "options",
    [{"error": 0}, {"error": 1}, {"lowest": 0}, {"lowest": 5, "highest": 5}, {"highest": math.inf}],
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError):
        Histogram(**options)


def test_wrong_arguments_are_refused():
    histogram = filled([1.0])
    for share in (-0.1, 1.1, math.nan):
        with pytest.raises(ValueError, match="share"):
            histogram.quantile(share)
    with pytest.raises(ValueError, match="times"):
        histogram.add(1.0, times=-1)
