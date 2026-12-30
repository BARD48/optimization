import random

import pytest

from experiments.indexing.strict_first_tiers import StrictFirstIndex, benchmark
from experiments.indexing.strict_first_tiers.baseline import ExhaustiveIndex


def random_corpus(pick, count):
    terms = "aaaabbbccdefgh"
    return [
        {term: pick.choice([0.1, 0.5, pick.random()]) for term in pick.sample(terms, 4)}
        for _ in range(count)
    ]


def test_scores_are_exact_the_budget_holds_and_complete_means_complete():
    pick = random.Random(29)
    incomplete = 0
    for _ in range(300):
        documents = random_corpus(pick, pick.randrange(40))
        index, full = StrictFirstIndex(documents), ExhaustiveIndex(documents)
        query = {term: pick.uniform(0, 2) for term in pick.sample("abcdefghxy", 4)}
        k = pick.randrange(6)
        budget = k + pick.randrange(40)
        hidden = set(pick.sample(range(40), pick.randrange(20)))

        def allowed(number, hidden=hidden):
            return number not in hidden

        found = index.search(
            query,
            k,
            budget=budget,
            allowed=allowed,
            common_share=pick.choice([0.1, 0.5, 1.0]),
            max_combinations=pick.choice([0, 1, 5, 32]),
        )
        truth = full.scores(query, allowed)
        assert all(truth[number] == score for number, score in found.hits)
        assert found.hits == sorted(found.hits, key=lambda hit: (-hit[1], hit[0]))
        assert found.scored <= budget and len(found.hits) == min(k, found.scored)
        assert len(found.hits) == min(k, len(truth))
        incomplete += not found.complete
        if found.complete:
            assert found.hits == full.search(query, k, allowed=allowed).hits
        if len(truth) < budget:
            assert found.complete and found.scored == len(truth)
    assert incomplete > 30


def test_the_documents_with_all_words_come_first_then_one_fewer():
    documents = [{"a": 1.0}, {"a": 1.0, "b": 1.0}, {"b": 1.0}, {"a": 1.0, "b": 1.0, "c": 1.0}]
    documents += [{"b": 1.0, "c": 1.0}]
    index = StrictFirstIndex(documents)
    query = {"a": 1.0, "b": 1.0, "c": 1.0}
    found = [index.search(query, 1, budget=n, common_share=1.0) for n in (1, 2, 3)]
    assert [sorted_hits.hits[0][0] for sorted_hits in found] == [3, 3, 3]
    assert [one.scored for one in found] == [1, 2, 3]


def test_within_a_tier_that_is_too_large_the_heaviest_are_taken_not_the_first_stored():
    documents = [{"a": 0.1}, {"a": 0.2}, {"a": 0.9}]
    found = StrictFirstIndex(documents).search({"a": 1.0}, 1, budget=1)
    assert found.hits == [(2, 0.9)] and not found.complete


def test_it_loses_one_rare_word_that_outweighs_two_common_ones():
    documents = [{"rare": 6.0}, {"a": 1.0, "b": 1.0}, {"a": 0.1}, {"b": 0.1}]
    query = {"rare": 1.0, "a": 1.0, "b": 1.0}
    index = StrictFirstIndex(documents)
    found = index.search(query, 1, budget=1, common_share=1.0)
    assert found.hits == [(1, 2.0)] and not found.complete
    assert ExhaustiveIndex(documents).search(query, 1).hits == [(0, 6.0)]


def test_the_filter_applies_in_every_tier_and_is_asked_once_for_a_document():
    documents = [{"a": 1.0, "b": 1.0}] * 5 + [{"a": 1.0}] * 5
    asked = []

    def allowed(number):
        asked.append(number)
        return number >= 4

    found = StrictFirstIndex(documents).search(
        {"a": 1.0, "b": 1.0}, 3, budget=4, allowed=allowed, common_share=1.0
    )
    assert [number for number, _ in found.hits] == [4, 5, 6] and found.scored == 4
    assert len(asked) == len(set(asked))


def test_the_number_of_combinations_is_bounded():
    pick = random.Random(3)
    terms = [f"t{n}" for n in range(30)]
    documents = [dict.fromkeys(pick.sample(terms, 10), 1.0) for _ in range(300)]
    query = dict.fromkeys(terms, 1.0)
    found = StrictFirstIndex(documents).search(
        query, 5, budget=301, common_share=1.0, max_combinations=40
    )
    holders = sum(len(document) for document in documents)
    assert found.read <= (40 + 1) * holders and found.complete


def test_nothing_to_find_and_wrong_numbers():
    index = StrictFirstIndex([{"a": 1.0}])
    for query in ({}, {"z": 1.0}):
        found = index.search(query, 3, budget=3)
        assert found.hits == [] and found.complete
    assert StrictFirstIndex([]).search({"a": 1.0}, 1, budget=1).hits == []
    assert index.search({"a": 1.0}, 0, budget=0).hits == []
    for k, options in ((-1, {"budget": 5}), (3, {"budget": 2})):
        with pytest.raises(ValueError, match="budget must be"):
            index.search({"a": 1.0}, k, **options)
    for options in ({"common_share": 0}, {"max_informative": 0}, {"max_combinations": -1}):
        with pytest.raises(ValueError, match="impossible"):
            index.search({"a": 1.0}, 1, budget=1, **options)


def test_the_benchmark_variants_give_right_scores():
    data = benchmark._data(400)
    reference, *others = (variant.run(variant.setup(data)) for variant in benchmark.SUITE.variants)
    assert all(benchmark.scores_are_right(reference, other) for other in others)
    assert benchmark.recall(others[0]) == 1.0  # exact pruning loses nothing
