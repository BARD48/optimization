from collections import Counter
from itertools import pairwise

import pytest

from velopt.measurement.balanced_order import balanced_orders, baseline
from velopt.measurement.balanced_order.benchmark import measure


def places_and_neighbours(orders):
    places = Counter((variant, place) for order in orders for place, variant in enumerate(order))
    neighbours = Counter(pair for order in orders for pair in pairwise(order))
    return places, neighbours


@pytest.mark.parametrize("count", [*range(2, 13), 20, 25, 40])
def test_places_and_neighbours_are_balanced(count):
    orders = balanced_orders(range(count))
    times = 2 if count % 2 else 1
    assert len(orders) == times * count
    assert all(sorted(order) == list(range(count)) for order in orders)
    places, neighbours = places_and_neighbours(orders)
    everywhere = [(v, p) for v in range(count) for p in range(count)]
    assert places == dict.fromkeys(everywhere, times)
    assert neighbours == {(a, b): times for a, b in everywhere if a != b}


@pytest.mark.parametrize("count", range(3, 13))
def test_a_rotation_is_not(count):
    orders = baseline.rotated_orders(range(count))
    assert len(orders) == len(balanced_orders(range(count)))
    _, neighbours = places_and_neighbours(orders)
    assert {(b - a) % count for a, b in neighbours} == {1}  # always the same neighbour


def test_small_and_empty_inputs():
    assert balanced_orders("A") == [("A",)] == baseline.rotated_orders("A")
    assert balanced_orders("AB") == [("A", "B"), ("B", "A")]
    for make in (balanced_orders, baseline.rotated_orders):
        with pytest.raises(ValueError, match="at least one"):
            make([])


def test_the_known_square_for_four():
    assert ["".join(order) for order in balanced_orders("ABCD")] == ["ABDC", "BCAD", "CDBA", "DACB"]


def test_objects_are_passed_on_and_may_be_equal():
    variants = [[], [], {}]
    for order in balanced_orders(variants):
        assert sorted(map(id, order)) == sorted(map(id, variants))


@pytest.mark.parametrize("count", range(3, 13))
def test_an_after_effect_hits_all_others_alike(count):
    assert measure(balanced_orders(range(count)), count).worst_error == pytest.approx(0)
    assert measure(baseline.rotated_orders(range(count)), count).worst_error > 20
