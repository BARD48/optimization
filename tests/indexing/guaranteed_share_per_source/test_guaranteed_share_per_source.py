import random

import pytest

from velopt.indexing.guaranteed_share_per_source import merge_with_floor, reachable_sources
from velopt.indexing.guaranteed_share_per_source.baseline import weighted_merge


def random_case(seed):
    pick = random.Random(seed)
    lists = {
        name: pick.sample(range(30), pick.randint(0, 12)) for name in "abc"[: pick.randint(1, 3)]
    }
    weights = {name: pick.choice([0.0, 0.2, 1.0, 1.0, 3.0]) for name in lists}
    return lists, weights, pick.randint(3, 15)


def test_floor_zero_is_the_plain_merge():
    for seed in range(200):
        lists, weights, size = random_case(seed)
        mine = merge_with_floor(lists, weights=weights, size=size, floor=0)
        assert [tuple(p) for p in mine] == weighted_merge(lists, weights=weights, size=size)


@pytest.mark.parametrize("floor", [1, 2])
def test_floors_are_kept_and_the_size_is_fixed(floor):
    for seed in range(200):
        lists, weights, size = random_case(seed)
        if floor * len(lists) > size:
            continue
        pool = merge_with_floor(lists, weights=weights, size=size, floor=floor)
        items = [p.item for p in pool]
        distinct = {item for found in lists.values() for item in found}
        assert len(items) == len(set(items)) == min(size, len(distinct))
        assert all(item in items for found in lists.values() for item in found[:floor])
        assert [p.score for p in pool] == sorted((p.score for p in pool), reverse=True)


def test_a_duplicate_counts_once_with_its_best_claim():
    pool = merge_with_floor({"a": [1, 2], "b": [2]}, weights={"a": 1, "b": 2}, size=5)
    assert [(p.item, p.source, p.rank) for p in pool] == [(2, "b", 1), (1, "a", 1)]


def test_ties_do_not_depend_on_the_order_of_the_mapping():
    weights = {"a": 1, "b": 1}
    one = merge_with_floor({"a": [1], "b": [2]}, weights=weights, size=2)
    other = merge_with_floor({"b": [2], "a": [1]}, weights=weights, size=2)
    assert one == other and [p.item for p in one] == [1, 2]


def test_reachability_agrees_with_the_merge():
    for seed in range(200):
        lists, weights, size = random_case(seed)
        apart = {name: [(name, item) for item in found] for name, found in lists.items()}
        lengths = {name: len(found) for name, found in lists.items()}
        pool = merge_with_floor(apart, weights=weights, size=size, floor=0)
        assert reachable_sources(lengths, weights=weights, size=size, floor=0) == {
            p.source for p in pool
        }


def test_a_floor_makes_every_source_with_entries_reachable():
    lengths = {"heavy": 100, "light": 5, "empty": 0}
    weights = {"heavy": 1, "light": 0.01, "empty": 1}
    assert reachable_sources(lengths, weights=weights, size=10, floor=0) == {"heavy"}
    assert reachable_sources(lengths, weights=weights, size=10) == {"heavy", "light"}


@pytest.mark.parametrize(
    "options",
    [
        {"size": 1, "weights": {"a": 1, "b": 1}},
        {"size": 5, "weights": {"a": 1}},
        {"size": 5, "weights": {"a": 1, "b": -1}},
        {"size": 5, "weights": {"a": 1, "b": float("nan")}},
        {"size": -1, "weights": {"a": 1, "b": 1}},
        {"size": 5, "weights": {"a": 1, "b": 1}, "floor": -1},
    ],
)
def test_refused_configurations(options):
    with pytest.raises(ValueError):
        merge_with_floor({"a": [1], "b": [2]}, **options)
    with pytest.raises(ValueError):
        reachable_sources({"a": 1, "b": 1}, **options)
