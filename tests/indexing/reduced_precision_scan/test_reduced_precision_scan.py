import math
import random

import pytest

from velopt.bench.data import vectors
from velopt.indexing.reduced_precision_scan import NarrowIndex, baseline, benchmark, exact_dot


class Shelf:
    """A list to read from that remembers what was asked for."""

    def __init__(self, stored):
        self.stored, self.asked = stored, []

    def read(self, numbers):
        self.asked.append(list(numbers))
        return [self.stored[number] for number in numbers]


def build(stored):
    shelf = Shelf(stored)
    index = NarrowIndex(len(stored[0]), shelf.read)
    assert [index.add(vector) for vector in stored] == list(range(len(stored)))
    return index, shelf


def by_hand(stored, query, k):
    scored = [(number, exact_dot(query, vector)) for number, vector in enumerate(stored)]
    return sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:k]


def test_with_everything_in_the_pool_the_answer_is_exact():
    stored = [*vectors(120, 16), [0.0] * 16, *vectors(5, 16)]  # the last five are repeated
    index, shelf = build(stored)
    for query in [*vectors(8, 16, seed=2), [0.0] * 16]:
        for k in (1, 7, 126, 500):
            found = index.search(query, k, pool=500)
            assert found == by_hand(stored, query, k)
            assert found == baseline.search_all(shelf.read, len(stored), query, k, block=17)


@pytest.mark.parametrize("pool", [5, 6, 20, 119])
def test_scores_are_exact_and_ordered_and_only_the_pool_is_read(pool):
    stored = vectors(120, 24)
    index, shelf = build(stored)
    for query in vectors(6, 24, seed=5):
        shelf.asked.clear()
        found = index.search(query, 5, pool=pool)
        assert [len(set(numbers)) for numbers in shelf.asked] == [pool]
        assert found == sorted(found, key=lambda pair: (-pair[1], pair[0]))
        assert len(dict(found)) == 5
        assert all(score == exact_dot(query, stored[number]) for number, score in found)


def test_a_small_pool_finds_nearly_everything_in_clustered_data():
    case = benchmark.make(400, 48)
    index, _ = build([list(vector) for vector in case.store.read(list(range(400)))])
    answers = [index.search(query, benchmark.K, pool=30) for query in case.queries]
    assert benchmark.recall(benchmark.Found(answers, case, 0, 0)) >= 0.95


def test_the_rounded_order_does_not_decide():
    """Two vectors that round to the same bytes are told apart by their exact values."""
    stored = [[1.0, 0.5000], [1.0, 0.5001], [1.0, -1.0], [-1.0, 0.0]]
    index, _ = build(stored)
    assert index._rows[0] == index._rows[1]
    assert [number for number, _ in index.search([1.0, 1.0], 2, pool=2)] == [1, 0]


def test_equal_scores_are_ordered_by_number_also_at_the_cut():
    stored = [[0.5, 0.5], [0.5, 0.5], [0.25, 0.75], [0.5, 0.5]]
    index, _ = build(stored)
    assert index.search([1.0, 1.0], 2, pool=2) == [(0, 1.0), (1, 1.0)]


def test_vectors_of_very_different_length_are_compared_rightly():
    pick = random.Random(4)
    stored = [
        [pick.uniform(-1, 1) * 10.0 ** pick.randint(-30, 30) for _ in range(8)] for _ in range(60)
    ]
    stored += [[0.0] * 8, [5e-324] * 8, [1e100] * 8]
    index, _ = build(stored)
    best = index.search([1.0] * 8, 1, pool=5)
    assert best == by_hand(stored, [1.0] * 8, 1)
    assert index.search([5e-324] * 8, 1, pool=5)  # rounds to a query of zeros; still an answer


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 1e101])
def test_only_finite_values_are_taken(bad):
    index, shelf = build([[1.0, 2.0], [3.0, 4.0]])
    for vector in ([bad, 1.0], [1.0, bad]):
        with pytest.raises(ValueError, match="finite"):
            index.add(vector)
        with pytest.raises(ValueError, match="finite"):
            index.search(vector, 1)
    assert len(index) == 2
    shelf.stored[1] = [bad, 1.0]  # damaged in the store afterwards
    with pytest.raises(ValueError, match="finite"):
        index.search([1.0, 1.0], 1)


def test_an_empty_index_and_k_zero_read_nothing():
    shelf = Shelf([])
    index = NarrowIndex(3, shelf.read)
    assert index.search([1.0, 2.0, 3.0], 5) == [] and len(index) == 0
    index.add([1.0, 2.0, 3.0])
    assert index.search([1.0, 2.0, 3.0], 0) == [] and shelf.asked == []


def test_wrong_arguments_are_refused():
    index, _ = build([[1.0, 2.0]])
    with pytest.raises(ValueError, match="dimensions"):
        NarrowIndex(0, lambda numbers: [])
    with pytest.raises(ValueError, match="expected 2"):
        index.add([1.0])
    with pytest.raises(ValueError, match="expected 2"):
        index.search([1.0, 2.0, 3.0], 1)
    with pytest.raises(ValueError, match="negative"):
        index.search([1.0, 2.0], -1)
    with pytest.raises(ValueError, match="pool"):
        index.search([1.0, 2.0], 3, pool=2)


def test_a_source_that_returns_too_few_or_raises():
    index = NarrowIndex(1, lambda numbers: [])
    index.add([1.0])
    with pytest.raises(ValueError, match="returned 0 vectors, not 1"):
        index.search([1.0], 1)

    def broken(numbers):
        raise OSError("disk")

    index = NarrowIndex(1, broken)
    index.add([1.0])
    with pytest.raises(OSError, match="disk"):
        index.search([1.0], 1)
