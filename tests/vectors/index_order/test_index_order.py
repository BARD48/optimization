import itertools
import random

import pytest

from velopt.vectors.index_order import baseline, order_by_index


def numbered(indexes):
    return [{"index": index, "place": place} for place, index in enumerate(indexes)]


def test_every_order_of_a_few_items():
    for size in range(6):
        for indexes in itertools.permutations(range(size)):
            items = numbered(indexes)
            result = order_by_index(items, count=size)
            assert [item["index"] for item in result] == list(range(size))
            assert all(any(item is given for given in items) for item in result)


def test_random_batches_and_faults_are_judged_as_by_the_baseline():
    pick = random.Random(1)
    verdicts = set()
    for _ in range(2000):
        size = pick.randrange(6)
        indexes = pick.sample(range(size), size)
        if indexes and pick.random() < 0.5:
            wrong = (-1, 0, size - 1, size, 10**30, True, 1.0, "1", None)
            indexes[pick.randrange(size)] = pick.choice(wrong)
        items = numbered(indexes)
        results = []
        for order in (baseline.order_by_index, order_by_index):
            try:
                results.append(order(items))
            except ValueError:
                results.append(ValueError)
        assert results[0] == results[1]
        verdicts.add(results[0] is ValueError)
    assert verdicts == {True, False}


@pytest.mark.parametrize(
    ("indexes", "message"),
    [
        ([0, 2], "item 1: the index 2 is not in 0 .. 1"),
        ([1, 2, 3], "item 2: the index 3 is not in 0 .. 2"),
        ([0, 1, 1], "item 2: the index 1 was there before"),
        ([-1, 0], "item 0: the index -1 is not in"),
        ([0, True], "item 1: the index True is not an integer"),
        ([0, 1.0], "item 1: the index 1.0 is not an integer"),
        (["0"], "item 0: the index '0' is not an integer"),
        ([None], "item 0: the index None is not an integer"),
    ],
)
def test_the_message_names_the_item(indexes, message):
    with pytest.raises(ValueError, match=message.replace("..", r"\.\.")):
        order_by_index(numbered(indexes))


def test_items_missing_at_the_end_need_the_count():
    items = numbered([1, 0])
    assert len(order_by_index(items)) == 2
    for count in (0, 1, 3):
        with pytest.raises(ValueError, match=f"expected {count} items, got 2"):
            order_by_index(items, count=count)


def test_another_index_function_and_its_errors():
    assert order_by_index("cab", index=lambda letter: ord(letter) - ord("a")) == ["a", "b", "c"]
    with pytest.raises(KeyError):
        order_by_index([{"number": 0}])
    assert order_by_index([]) == order_by_index([], count=0) == []


def test_items_can_be_anything_even_none():
    values = {"a": 1, "b": 0}
    assert order_by_index([None], index=lambda item: 0) == [None]
    assert order_by_index(["a", "b"], index=values.get) == ["b", "a"]
    items = numbered([1, 0])
    order_by_index(items)
    assert [item["index"] for item in items] == [1, 0]
