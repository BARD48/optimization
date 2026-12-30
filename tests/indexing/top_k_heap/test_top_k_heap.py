import random
import weakref
from typing import ClassVar

import pytest

from velopt.indexing.top_k_heap import baseline, top_k


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("key", [None, lambda row: row[0], lambda row: -row[0]])
def test_it_is_the_head_of_the_sorted_list(key, reverse):
    pick = random.Random(10)
    for count in (0, 1, 2, 9, 60):
        rows = [(pick.randrange(6), pick.randrange(3)) for _ in range(count)]
        for k in range(count + 3):
            expected = baseline.top_k(rows, k, key=key, reverse=reverse)
            assert top_k(rows, k, key=key, reverse=reverse) == expected
            assert top_k(iter(rows), k, key=key, reverse=reverse) == expected


class Item:
    """Equal by rank, told apart by name; knows how many of its kind are alive."""

    alive: ClassVar = weakref.WeakSet()
    most = 0

    def __init__(self, rank, name):
        self.rank, self.name = rank, name
        Item.alive.add(self)
        Item.most = max(Item.most, len(Item.alive))

    def __lt__(self, other):
        return self.rank < other.rank


@pytest.mark.parametrize("reverse", [False, True])
def test_equal_items_keep_their_order(reverse):
    items = [Item(number % 3, number) for number in range(100)]
    for k in (1, 5, 40, 100):
        found = [item.name for item in top_k(items, k, reverse=reverse)]
        assert found == [item.name for item in sorted(items, reverse=reverse)[:k]]
        found = [item.name for item in top_k(iter(items), k, reverse=reverse)]
        assert found == [item.name for item in sorted(items, reverse=reverse)[:k]]


@pytest.mark.parametrize("order", ["random", "best last"])
def test_a_stream_is_never_held(order):
    pick = random.Random(11)
    ranks = list(range(3000, 0, -1))
    if order == "random":
        pick.shuffle(ranks)
    Item.alive.clear()
    Item.most = 0
    found = top_k((Item(rank, None) for rank in ranks), 10)
    assert [item.rank for item in found] == list(range(1, 11))
    assert Item.most <= 13


def test_the_key_is_asked_once_per_item():
    asked = []
    for k in (3, 90):
        asked.clear()
        top_k(range(100), k, key=lambda item: asked.append(item) or -item)
        assert sorted(asked) == list(range(100))


def test_other_collections_and_their_order():
    assert top_k({"b": 1, "a": 2}, 1) == ["a"]
    assert top_k("banana", 2) == ["a", "a"]
    assert top_k({3, 1, 2}, 2) == [1, 2]


def test_wrong_arguments():
    with pytest.raises(ValueError, match="negative"):
        top_k([1], -1)
    for k in (1, 2):
        with pytest.raises(TypeError):
            top_k(iter([1, "a", 2]), k)
