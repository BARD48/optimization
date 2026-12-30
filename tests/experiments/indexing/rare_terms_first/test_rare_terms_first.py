import random

import pytest

from experiments.indexing.rare_terms_first import RareFirstIndex
from experiments.indexing.rare_terms_first.baseline import FullIndex


def random_corpus(pick, count):
    terms = "aaaabbbccdefgh"
    return [
        {term: pick.choice([0.1, 0.5, pick.random()]) for term in pick.sample(terms, 4)}
        for _ in range(count)
    ]


def test_returned_scores_and_their_order_are_exact():
    pick = random.Random(29)
    incomplete = 0
    for _ in range(100):
        documents = random_corpus(pick, pick.randrange(40))
        index, full = RareFirstIndex(documents), FullIndex(documents)
        query = {term: pick.uniform(0, 2) for term in pick.sample("abcdefghxy", 4)}
        k = pick.randrange(6)
        found = index.search(query, k, enough=k + pick.randrange(10))
        truth = full.scores(query)
        assert all(truth[document] == score for document, score in found.hits)
        assert found.hits == sorted(found.hits, key=lambda hit: (-hit[1], hit[0]))
        assert len(found.hits) == min(k, len(truth))
        incomplete += not found.complete
        if found.complete:
            assert found.hits == full.search(query, k).hits
    assert incomplete > 10


def test_it_is_exact_when_every_term_is_used():
    pick = random.Random(30)
    documents = random_corpus(pick, 200)
    query = {"a": 1.0, "c": 1.5, "h": 0.5}
    found = RareFirstIndex(documents).search(query, 10, enough=201)
    assert found.complete and found.hits == FullIndex(documents).search(query, 10).hits


def test_it_loses_the_best_document_when_only_common_terms_find_it():
    documents = [{"rare": 1.0}, {"a": 5.0, "b": 5.0}, {"a": 0.1}, {"b": 0.1}]
    query = {"rare": 1.0, "a": 1.0, "b": 1.0}
    found = RareFirstIndex(documents).search(query, 1, enough=1)
    assert found.hits == [(0, 1.0)] and found.scored == 1 and not found.complete
    assert FullIndex(documents).search(query, 1).hits == [(1, 10.0)]


def test_only_candidates_of_the_rarest_terms_are_scored():
    documents = [{"common": 1.0} for _ in range(1000)] + [{"rare": 1.0, "common": 1.0}] * 5
    found = RareFirstIndex(documents).search({"common": 1.0, "rare": 1.0}, 3, enough=3)
    assert found.scored == 5
    assert found.hits == [(1000, 2.0), (1001, 2.0), (1002, 2.0)]


def test_nothing_to_find_and_wrong_numbers():
    index = RareFirstIndex([{"a": 1.0}])
    for query in ({}, {"z": 1.0}):
        found = index.search(query, 3, enough=3)
        assert found.hits == [] and found.complete
    assert index.search({"a": 1.0}, 0, enough=0).hits == []
    for k, enough in ((-1, 5), (3, 2)):
        with pytest.raises(ValueError, match="enough must be"):
            index.search({"a": 1.0}, k, enough=enough)
