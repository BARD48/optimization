import random

import pytest

from velopt.caching.parameter_snapping import snap
from velopt.caching.parameter_snapping.benchmark import SUITE, within_one_step

ALLOWED = (10, 20, 50, 100)


@pytest.mark.parametrize(
    ("value", "larger", "nearest"),
    [
        (-5, 10, 10),
        (10, 10, 10),
        (10.001, 20, 10),
        (15, 20, 20),
        (14.999, 20, 10),
        (20, 20, 20),
        (34, 50, 20),
        (35, 50, 50),
        (99, 100, 100),
        (100, 100, 100),
    ],
)
def test_known_values(value, larger, nearest):
    assert snap(value, ALLOWED) == larger
    assert snap(value, ALLOWED, never_smaller=False) == nearest


def test_above_the_largest():
    for value in (100.1, float("inf")):
        with pytest.raises(ValueError, match="above the largest allowed value, 100"):
            snap(value, ALLOWED)
        assert snap(value, ALLOWED, never_smaller=False) == 100


def test_random_values_against_a_plain_search():
    pick = random.Random(12)
    for _ in range(300):
        allowed = sorted({pick.randint(-50, 50) / pick.choice((1, 4)) for _ in range(6)})
        values = sorted(pick.uniform(-60, allowed[-1]) for _ in range(20)) + allowed
        for value in values:
            larger = snap(value, allowed)
            assert larger == min(a for a in allowed if a >= value)
            near = snap(value, allowed, never_smaller=False)
            assert abs(near - value) == min(abs(a - value) for a in allowed)
            assert snap(larger, allowed) == larger
            assert snap(near, allowed, never_smaller=False) == near
        ordered = sorted(values)
        for option in (True, False):
            results = [snap(value, allowed, never_smaller=option) for value in ordered]
            assert results == sorted(results)


def test_a_single_allowed_value():
    assert snap(3, [7]) == 7
    assert snap(9, [7], never_smaller=False) == 7


@pytest.mark.parametrize("allowed", [(), (2, 1), (1, 1), (float("nan"),), (1, float("nan"), 3)])
def test_wrong_allowed_values(allowed):
    with pytest.raises(ValueError, match="ascending"):
        snap(1, allowed)


def test_not_a_number():
    with pytest.raises(ValueError, match="not a number"):
        snap(float("nan"), ALLOWED)


def test_the_comparison_of_the_benchmark_accepts_only_the_next_step():
    exact, snapped = (variant.run([100, 128, 129, 1000]) for variant in SUITE.variants)
    assert exact.widths == [100, 128, 129, 1000]
    assert snapped.widths == [128, 128, 256, 1024]
    assert (exact.rendered, snapped.rendered) == (4, 3)
    assert within_one_step(exact, snapped)
    snapped.widths[0] = 256
    assert not within_one_step(exact, snapped)
