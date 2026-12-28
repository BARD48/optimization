import random

import pytest

from velopt.caching.batch_reuse import compute_missing
from velopt.caching.batch_reuse.baseline import compute_all


class Function:
    """Doubles numbers and remembers the batches it was given."""

    def __init__(self):
        self.batches = []

    def __call__(self, batch):
        self.batches.append(list(batch))
        return [item * 2 for item in batch]


def same(item):
    return item


def test_random_batches_give_the_same_as_computing_everything():
    pick, store, function, given = random.Random(3), {}, Function(), 0
    for _ in range(200):
        batch = [pick.randrange(60) for _ in range(pick.randrange(12))]
        given += len(batch)
        expected = compute_all(batch, Function())
        assert compute_missing(batch, function, store=store, key=same) == expected
    sent = [item for batch in function.batches for item in batch]
    assert len(sent) == len(set(sent)) == len(store) <= 60 < given
    assert all(function.batches)


def test_only_new_and_different_items_are_sent_in_their_order():
    store, function = {}, Function()
    compute_missing([5, 1], function, store=store, key=same)
    assert compute_missing([9, 5, 7, 9, 1, 8, 7], function, store=store, key=same) == [
        18,
        10,
        14,
        18,
        2,
        16,
        14,
    ]
    assert function.batches == [[5, 1], [9, 7, 8]]


@pytest.mark.parametrize("batch", [[], [1], [1, 1, 1]])
def test_nothing_missing_means_no_call(batch):
    function = Function()
    result = compute_missing(iter(batch), function, store={1: "known"}, key=same)
    assert result == ["known"] * len(batch) and function.batches == []


def test_the_key_decides_what_is_the_same():
    store, function = {}, Function()
    result = compute_missing(["a", "A", "b"], function, store=store, key=str.lower)
    assert result == ["aa", "aa", "bb"] and store == {"a": "aa", "b": "bb"}


@pytest.mark.parametrize("change", [lambda r: r[:-1], lambda r: [*r, 0], lambda r: []])
def test_a_wrong_number_of_results_is_an_error_and_stores_nothing(change):
    store = {1: 2}
    with pytest.raises(ValueError, match="2 items were given"):
        compute_missing([1, 2, 3], lambda b: change([i * 2 for i in b]), store=store, key=same)
    assert store == {1: 2}


def test_a_failure_stores_nothing_and_can_be_repeated():
    store = {}

    def fail(batch):
        raise TimeoutError("slow")

    with pytest.raises(TimeoutError):
        compute_missing([1, 2], fail, store=store, key=same)
    assert store == {}
    assert compute_missing([1, 2], Function(), store=store, key=same) == [2, 4]


def test_none_is_a_result():
    store, calls = {}, []

    def nothing(batch):
        calls.append(batch)
        return [None] * len(batch)

    for _ in range(2):
        assert compute_missing([1, 2], nothing, store=store, key=same) == [None, None]
    assert calls == [[1, 2]]


def test_a_store_that_forgets_at_once_does_not_lose_results():
    class Forgetful(dict):
        def get(self, key, default=None):
            return self.pop(key, default)

    store = Forgetful({1: "one", 2: "two"})
    result = compute_missing([1, 3, 1, 2], lambda batch: ["three"], store=store, key=same)
    assert result == ["one", "three", "one", "two"]


def test_any_sequence_of_results_will_do():
    assert compute_missing([1, 2], lambda batch: (3, 4), store={}, key=same) == [3, 4]
