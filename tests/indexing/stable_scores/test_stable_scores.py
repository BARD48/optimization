import math
import random
import struct
from fractions import Fraction
from itertools import permutations

import pytest

from velopt.indexing.stable_scores import baseline, benchmark, rank_key, stable_sum


def bits(value):
    return struct.pack("<d", value)


@pytest.mark.parametrize(
    "terms",
    [
        [0.1, 0.2, 0.3],
        [1e16, 1.0, -1e16, 1e-9],
        [1e308, 1e308, -1e308, -1e308, 3.5],
        [1.7e308, 1.7e308, -1.7e308],
        [5e-324, -5e-324, 5e-324, 1.0],
        [-0.0, 0.0, -0.0],
        [0.1, 0.1, 0.7, -0.9, 1e-17],
        [],
    ],
)
def test_every_order_gives_the_same_bits(terms):
    results = {bits(stable_sum(order)) for order in permutations(terms)}
    assert results == {bits(float(sum(map(Fraction, terms))) + 0.0)}


def test_grouping_by_source_does_not_matter_if_the_terms_are_passed_on():
    pick = random.Random(2)
    for _ in range(100):
        terms = [pick.uniform(-1, 1) * 10.0 ** pick.randint(-12, 12) for _ in range(40)]
        expected = bits(stable_sum(terms))
        for _ in range(5):
            pick.shuffle(terms)
            assert bits(stable_sum(iter(terms))) == expected


def test_the_plain_sum_does_depend_on_the_order():
    assert baseline.running_sum([0.1, 0.2, 0.3]) != baseline.running_sum([0.3, 0.2, 0.1])


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_only_finite_terms_are_added(bad):
    with pytest.raises(ValueError, match="finite"):
        stable_sum([1.0, bad])


def test_a_sum_beyond_the_floats_is_an_error_in_every_order():
    for order in permutations([1.7e308, 1.7e308, -1e300]):
        with pytest.raises(OverflowError):
            stable_sum(order)


def test_the_ranking_is_the_same_for_every_permutation_of_the_terms():
    terms = [0.1, 0.2, 0.3, 0.7]
    orders = list(permutations(terms))
    assert len({baseline.running_sum(order) for order in orders}) > 1
    pick = random.Random(5)
    for _ in range(100):
        summed = {name: baseline.running_sum(pick.choice(orders)) for name in "dbca"}
        summed["best"] = 1.4
        exact = {name: stable_sum(pick.choice(orders)) for name in "dbca"} | {"best": 1.4}
        expected = ["best", "a", "b", "c", "d"]
        assert sorted(summed, key=lambda name: rank_key(summed[name], name)) == expected
        assert sorted(exact, key=lambda name: (-exact[name], name)) == expected


def test_the_border_of_the_rounding_is_where_the_documentation_says():
    below, above = 0.12345678949999, 0.12345678950001
    assert rank_key(below, 0)[0] != rank_key(above, 0)[0]
    # Two neighbours among the floats, and still on two sides.
    border = 0.1234567895
    left, right = sorted(
        {rank_key(math.nextafter(border, way), 0)[0] for way in (0.0, 1.0)}
        | {rank_key(border, 0)[0]}
    )
    assert abs(left - right) == pytest.approx(1e-9)
    # The same distance away from a border makes no difference.
    middle = 0.123456789
    assert len({rank_key(math.nextafter(middle, way), 0)[0] for way in (0.0, 1.0)}) == 1


@pytest.mark.parametrize("scale", [1e-200, 1e-3, 1.0, 1e9, 1e200])
def test_digits_are_significant_digits(scale):
    assert rank_key(1.0000000001 * scale, 0) == rank_key(1.0 * scale, 0)
    assert rank_key(1.0001 * scale, 0) < rank_key(1.0 * scale, 0)
    assert rank_key(1.0001 * scale, 0, digits=3) == rank_key(1.0 * scale, 0, digits=3)


def test_order_of_unusual_scores():
    scores = [math.inf, 3.0, 0.0, -2.0, -math.inf]
    assert sorted(scores, key=lambda score: rank_key(score, 0)) == scores
    assert rank_key(-0.0, "a") < rank_key(0.0, "b") and rank_key(0.0, "a") < rank_key(-0.0, "b")
    assert bits(rank_key(0.0, 0)[0]) == bits(rank_key(-0.0, 0)[0])
    value = 0.1 + 0.2
    assert rank_key(value, 0, digits=17)[0] == -value


def test_what_cannot_be_ordered_is_refused():
    with pytest.raises(ValueError, match="NaN"):
        rank_key(math.nan, 0)
    for digits in (0, 18):
        with pytest.raises(ValueError, match="digits"):
            rank_key(1.0, 0, digits=digits)


def test_one_ranking_and_not_several():
    runs = benchmark.make(200)
    counts = [
        benchmark.SUITE.observe(variant.run(runs))["different_rankings"]
        for variant in benchmark.SUITE.variants
    ]
    assert counts[0] > 1 and counts[1:] == [1, 1]
