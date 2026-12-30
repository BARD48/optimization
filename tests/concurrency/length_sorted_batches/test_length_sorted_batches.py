import itertools
import random

import pytest

from velopt.concurrency.length_sorted_batches import (
    PaddedBatch,
    baseline,
    batches_by_length,
    map_by_length,
)


def lengths(pick, count):
    kind = pick.choice(("equal", "small", "wide", "zero"))
    draw = {
        "equal": lambda: 7,
        "small": lambda: pick.randrange(10),
        "wide": lambda: int(pick.expovariate(0.02)),
        "zero": lambda: 0,
    }[kind]
    return [draw() for _ in range(count)]


def same(size):
    return size


@pytest.mark.parametrize("seed", range(40))
def test_every_item_once_within_budget_and_window(seed):
    pick = random.Random(seed)
    items = lengths(pick, pick.randrange(300))
    budget, window = pick.randrange(1, 400), pick.choice((1, 2, 17, 100, 1000))
    batches = list(batches_by_length(items, budget=budget, window=window, size=same))
    found = [index for batch in batches for index in batch.indexes]
    assert sorted(found) == list(range(len(items)))
    for batch in batches:
        assert batch.items == [items[index] for index in batch.indexes]
        assert batch.longest == max(1, *batch.items)
        assert batch.cells <= budget or len(batch.items) == 1
        assert len({index // window for index in batch.indexes}) == 1
    # whole windows come one after the other
    assert [index // window for index in found] == sorted(index // window for index in found)


@pytest.mark.parametrize("seed", range(20))
def test_results_come_in_the_order_of_the_items(seed):
    pick = random.Random(seed)
    items = [pick.randbytes(size) for size in lengths(pick, 200)]
    options = {"budget": pick.randrange(1, 500), "window": pick.choice((1, 13, 64, 500))}
    compute = lambda batch: [item.hex() for item in batch]  # noqa: E731
    assert list(map_by_length(compute, items, **options)) == [item.hex() for item in items]


@pytest.mark.parametrize("seed", range(20))
def test_mixed_lengths_need_fewer_cells(seed):
    pick = random.Random(seed)
    items = [int(pick.expovariate(0.02)) for _ in range(500)]
    in_order = sum(b.cells for b in baseline.batches_in_order(items, budget=600, size=same))
    by_length = sum(
        b.cells for b in batches_by_length(items, budget=600, window=len(items), size=same)
    )
    assert sum(items) <= by_length < in_order


@pytest.mark.parametrize("seed", range(10))
def test_the_usual_way_keeps_to_the_budget_too(seed):
    pick = random.Random(seed)
    items, budget = lengths(pick, 200), pick.randrange(1, 300)
    batches = list(baseline.batches_in_order(items, budget=budget, size=same))
    assert [index for batch in batches for index in batch.indexes] == list(range(200))
    assert all(batch.cells <= budget or len(batch.items) == 1 for batch in batches)
    assert all(batch.longest == max(1, *batch.items) for batch in batches)


def test_an_oversized_item_goes_alone():
    batches = list(batches_by_length(["x" * 50, "a", "bb", "y" * 60], budget=10))
    assert [batch.indexes for batch in batches] == [(1, 2), (0,), (3,)]
    assert batches[-1] == PaddedBatch((3,), ["y" * 60], 60)


def test_equal_sizes_keep_their_order():
    batches = list(batches_by_length(["b1", "a", "b2", "c", "b3"], budget=5))
    assert [batch.items for batch in batches] == [["a", "c"], ["b1", "b2"], ["b3"]]


@pytest.mark.parametrize("items", [[], [""], ["", "", ""], ["abc"]])
def test_nothing_or_nearly_nothing(items):
    assert list(map_by_length(lambda batch: batch, items, budget=2)) == items


def test_empty_items_count_as_one_cell():
    batches = list(batches_by_length([""] * 10, budget=4))
    assert [len(batch.items) for batch in batches] == [4, 4, 2]


def test_an_endless_stream_is_read_one_window_ahead():
    read = 0

    def stream():
        nonlocal read
        for read in itertools.count(1):
            yield "x" * (read * 7 % 23)

    results = map_by_length(
        lambda batch: [len(text) for text in batch], stream(), budget=99, window=50
    )
    assert read == 0
    for number in range(1, 501):
        assert next(results) == number * 7 % 23
        assert read <= (number + 49) // 50 * 50


def test_an_error_of_the_computation_is_passed_on():
    def compute(batch):
        if "bad" in batch:
            raise OSError("model")
        return batch

    results = map_by_length(compute, ["a", "bad", "c"], budget=2)
    assert next(results) == "a"
    with pytest.raises(OSError, match="model"):
        list(results)


@pytest.mark.parametrize("wrong", [lambda batch: batch[1:], lambda batch: [*batch, "more"]])
def test_a_wrong_number_of_results_is_noticed(wrong):
    with pytest.raises(ValueError, match="results for 3 items"):
        list(map_by_length(wrong, ["a", "b", "c"], budget=100))


def test_wrong_arguments_are_refused_at_once():
    for options in ({"budget": 0}, {"budget": 1, "window": 0}):
        with pytest.raises(ValueError, match="at least 1"):
            batches_by_length([], **options)
    with pytest.raises(ValueError, match="item 1 is negative"):
        list(batches_by_length([3, -1], budget=9, size=same))
