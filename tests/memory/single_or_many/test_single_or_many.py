import random

import pytest

from velopt.memory._held import held_bytes
from velopt.memory.single_or_many import OneOrMany
from velopt.memory.single_or_many.baseline import DictOfLists


@pytest.mark.parametrize("seed", range(5))
def test_it_answers_like_a_dictionary_of_lists(seed):
    pick = random.Random(seed)
    pairs = [(pick.randrange(40), pick.randrange(5)) for _ in range(100)]
    compact, lists = OneOrMany(pairs), DictOfLists(pairs)
    assert list(compact.items()) == list(lists.items())
    assert len(compact) == len(lists)
    assert list(compact) == list(dict.fromkeys(key for key, _ in pairs))
    for key in range(42):
        assert compact.get(key) == lists.get(key)
        assert (key in compact) == bool(lists.get(key))


@pytest.mark.parametrize("count", [1, 2, 3, 20])
@pytest.mark.parametrize(
    "value", [None, (), (1, 2), [], [1, 2], "text", 0, {"a": 1}], ids=lambda value: repr(value)
)
def test_any_value_comes_back_as_it_is_in_a_tuple(value, count):
    held = OneOrMany()
    for _ in range(count):
        held.add("key", value)
    assert held["key"] == (value,) * count
    assert type(held["key"]) is tuple and all(item is value for item in held["key"])
    assert held.get("key") == held["key"] and list(held.items()) == [("key", (value,) * count)]


def test_adding_never_changes_a_value_that_is_a_list():
    first = [1, 2]
    held = OneOrMany([("key", first)])
    held.add("key", 3)
    assert first == [1, 2] and held["key"] == ([1, 2], 3)


def test_order_and_duplicates_are_kept():
    held = OneOrMany([("b", 2), ("a", 9), ("b", 1), ("b", 2)])
    assert held["b"] == (2, 1, 2) and list(held) == ["b", "a"]


def test_an_absent_key_is_reported_and_not_created():
    held = OneOrMany()
    assert held.get("x") == () and "x" not in held and len(held) == 0
    with pytest.raises(KeyError):
        held["x"]
    assert len(held) == 0 and list(held.items()) == []


def test_what_was_read_does_not_follow_later_changes():
    held = OneOrMany([("a", 1), ("a", 2)])
    before = held["a"]
    held.add("a", 3)
    assert before == (1, 2) and held["a"] == (1, 2, 3)


def test_lone_values_cost_no_list():
    pairs = [(n, n) for n in range(2000)]
    saved = held_bytes(DictOfLists(pairs)) - held_bytes(OneOrMany(pairs))
    assert saved > 2000 * 50
