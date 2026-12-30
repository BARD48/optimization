import pytest

from experiments.vectors.binary_rescore import (
    SignIndex,
    baseline,
    benchmark,
    exact_score,
    optimized,
)
from velopt.bench.data import vectors


def test_a_full_pool_gives_the_exact_result():
    stored = [*vectors(150, 24), [0.0] * 24, *vectors(5, 24)]  # the last five are repeated
    index = SignIndex(stored)
    for query in vectors(10, 24, seed=2):
        for k in (1, 7, 156, 500):
            assert index.search(query, k, pool=500) == baseline.search(stored, query, k)


def test_scores_are_exact_and_ordered_for_any_pool():
    case = benchmark.grouped(300, 32)
    index = SignIndex(case.vectors)
    for query in case.queries:
        best = baseline.search(case.vectors, query, 5)
        for pool in (5, 6, 20, 100):
            answer = index.search(query, 5, pool=pool)
            assert len({at for at, _ in answer}) == len(answer) == 5
            assert answer == sorted(answer, key=lambda pair: (-pair[1], pair[0]))
            assert all(score == exact_score(query, case.vectors[at]) for at, score in answer)
            assert all(mine <= true for (_, mine), (_, true) in zip(answer, best, strict=True))


def test_only_the_pool_is_scored(monkeypatch):
    scored = []
    monkeypatch.setattr(optimized, "exact_score", lambda a, b: scored.append(b) or 0.0)
    index = SignIndex(vectors(200, 16))
    index.search([1.0] * 16, 3, pool=17)
    assert len(scored) == 17
    index.search([1.0] * 16, 3)
    assert len(scored) == 17 + 30


def test_a_true_neighbour_can_be_missed():
    # The best score belongs to a vector with one large component and the wrong signs elsewhere.
    stored = [[10.0, -0.1, -0.1, -0.1], [0.1, 0.1, 0.1, 0.1], [0.2, 0.1, 0.1, 0.1]]
    query = [1.0, 0.1, 0.1, 0.1]
    assert baseline.search(stored, query, 1)[0][0] == 0
    assert SignIndex(stored).search(query, 1, pool=2)[0][0] == 2
    assert SignIndex(stored).search(query, 1, pool=3)[0][0] == 0


def test_the_signs():
    assert optimized._signs([1.0, -1.0, 0.0, 2.0]) == 0b1001
    assert optimized._signs([]) == 0
    assert optimized._signs([1.0] * 5000).bit_count() == 5000


def test_refusals_and_an_empty_index():
    index = SignIndex([[1.0, 2.0]])
    for k, pool in ((0, None), (-1, None), (2, 1), (1, 0)):
        with pytest.raises(ValueError, match="pool"):
            index.search([1.0, 2.0], k, pool=pool)
    with pytest.raises(ValueError, match="expected 2 components"):
        index.search([1.0], 1)
    with pytest.raises(ValueError, match="different lengths"):
        SignIndex([[1.0], [1.0, 2.0]])
    assert SignIndex([]).search([1.0], 3) == []
