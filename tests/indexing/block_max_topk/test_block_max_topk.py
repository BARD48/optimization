import math
import random

import pytest

from velopt.indexing.block_max_topk import BlockMaxIndex, baseline


def brute_force(documents, query, k):
    """Straight from the definition, without any index."""
    scored = []
    for number, weights in enumerate(documents):
        if any(term in weights for term in query):
            score = 0.0
            for term, factor in query.items():
                if term in weights:
                    score += factor * weights[term]
            scored.append((number, score))
    return sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:k]


def random_corpus(pick, count, weights):
    terms = "abcdefgh"
    return [
        {term: weights(pick) for term in pick.sample(terms, pick.randrange(len(terms)))}
        for _ in range(count)
    ]


@pytest.mark.parametrize("block_size", [1, 2, 7, 1000])
@pytest.mark.parametrize(
    "weights",
    [lambda pick: float(pick.randint(0, 3)), lambda pick: pick.random(), lambda _: 0.1],
    ids=["many ties", "floats", "all alike"],
)
def test_hits_scores_and_order_are_those_of_brute_force(block_size, weights):
    pick = random.Random(block_size)
    for count in (0, 1, 5, 60):
        documents = random_corpus(pick, count, weights)
        index = BlockMaxIndex(documents, block_size=block_size)
        full = baseline.FullIndex(documents)
        for _ in range(8):
            query = {
                term: pick.choice([0.0, 0.1, 1.0, 2.5]) for term in pick.sample("abcdefghxy", 4)
            }
            for k in (0, 1, 3, 10, count, count + 5):
                expected = brute_force(documents, query, k)
                assert index.search(query, k).hits == expected
                assert full.search(query, k).hits == expected


def test_a_tie_in_a_later_block_is_won_by_the_lower_number():
    # Block 1 has the higher bound and is opened first; block 0 holds an equal score.
    documents = [{"a": 2.0}, {"b": 0.5}, {"a": 2.0}, {"b": 1.0}]
    index = BlockMaxIndex(documents, block_size=2)
    assert index.search({"a": 1.0, "b": 1.0}, 1).hits == [(0, 2.0)]


def test_hopeless_blocks_are_not_scored():
    documents = [{"a": 1.0}] * 1000 + [{"a": 5.0}] * 10 + [{"a": 1.0}] * 1000
    found = BlockMaxIndex(documents, block_size=10).search({"a": 1.0}, 10)
    assert found.hits == [(number, 5.0) for number in range(1000, 1010)]
    assert found.scored == 10
    assert baseline.FullIndex(documents).search({"a": 1.0}, 10).scored == 2010


def test_bounds_hold_to_the_last_digit():
    """Weights whose sums are rounded: a bound that is off by one digit would lose a hit."""
    pick = random.Random(3)
    for _ in range(200):
        documents = [
            {term: pick.random() * 10 ** pick.randint(-8, 8) for term in "abcdef"} for _ in range(6)
        ]
        query = {term: pick.random() for term in "fbdace"}
        assert BlockMaxIndex(documents, block_size=1).search(query, 2).hits == brute_force(
            documents, query, 2
        )


def test_unknown_terms_and_empty_queries_find_nothing():
    index = BlockMaxIndex([{"a": 1.0}, {}])
    for query in ({}, {"z": 1.0}):
        found = index.search(query, 5)
        assert found.hits == [] and found.scored == 0


@pytest.mark.parametrize("weight", [-0.1, math.inf, math.nan])
def test_weights_that_break_the_bounds_are_refused(weight):
    with pytest.raises(ValueError, match="document 1"):
        BlockMaxIndex([{"a": 1.0}, {"b": weight}])
    with pytest.raises(ValueError, match="query weight"):
        BlockMaxIndex([{"a": 1.0}]).search({"zzz": weight}, 1)


def test_impossible_sizes_are_refused():
    with pytest.raises(ValueError, match="block_size"):
        BlockMaxIndex([], block_size=0)
    with pytest.raises(ValueError, match="k must"):
        BlockMaxIndex([]).search({}, -1)
