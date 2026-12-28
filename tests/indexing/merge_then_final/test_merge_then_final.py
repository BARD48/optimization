import math
import random

import pytest

from velopt.indexing.merge_then_final import baseline, benchmark, search_parts


class Final:
    """Scores by a table and remembers each call."""

    def __init__(self, worth):
        self.worth, self.calls = worth, []

    def __call__(self, candidates):
        self.calls.append(list(candidates))
        return [self.worth[candidate] for candidate in candidates]


def test_the_union_reaches_the_final_stage_once_and_the_answer_is_the_same():
    pick = random.Random(1)
    for _ in range(200):
        worth = dict(enumerate(pick.sample(range(100), 30)))
        lists = [pick.sample(range(30), pick.randrange(12)) for _ in range(pick.randrange(5))]
        k = pick.randint(1, 8)
        once, often = Final(worth), Final(worth)
        found = search_parts(range(len(lists)), lists.__getitem__, once, k)
        usual = baseline.search_each(range(len(lists)), lists.__getitem__, often, k)
        assert found.hits == usual.hits
        union = {candidate for one in lists for candidate in one}
        assert len(once.calls) == bool(union) and found.left_out == 0
        if union:
            assert set(once.calls[0]) == union and len(once.calls[0]) == len(union) == found.scored


@pytest.mark.parametrize("per_part", [1, 2])
def test_a_part_with_many_candidates_does_not_crowd_out_another(per_part):
    lists = {"many": [f"m{n}" for n in range(50)], "few": ["f0", "f1"], "one": ["o0"], "none": []}
    final = Final(dict.fromkeys([c for one in lists.values() for c in one], 1))
    found = search_parts(lists, lists.get, final, 3, max_final=10, per_part=per_part)
    (scored,) = final.calls
    assert len(scored) == found.scored == 10 and found.left_out == 43
    for name, candidates in lists.items():
        assert set(candidates[:per_part]) <= set(scored), name


def test_under_a_limit_the_rest_goes_in_rank_by_rank():
    lists = {"a": ["a0", "a1", "a2", "a3"], "b": ["b0", "a1", "b2"]}
    final = Final(dict.fromkeys(["a0", "a1", "a2", "a3", "b0", "b2"], 0))
    search_parts(lists, lists.get, final, 1, max_final=5)
    assert final.calls == [["a0", "b0", "a1", "a2", "b2"]]


def test_a_limit_above_the_union_leaves_nothing_out():
    lists = {"a": [1, 2], "b": [2, 3]}
    found = search_parts(lists, lists.get, Final({1: 1, 2: 3, 3: 2}), 9, max_final=100)
    assert found.hits == [(2, 3), (3, 2), (1, 1)] and (found.scored, found.left_out) == (3, 0)


def test_a_candidate_repeated_within_one_part_counts_once():
    final = Final({"x": 1, "y": 2})
    assert search_parts(["p"], lambda part: iter("xxyx"), final, 5).hits == [("y", 2), ("x", 1)]
    assert final.calls == [["x", "y"]]


def test_equal_scores_stay_in_the_order_of_merging():
    lists = {"a": ["a0", "a1"], "b": ["b0", "b1"]}
    final = Final(dict.fromkeys(["a0", "a1", "b0", "b1"], 0.5))
    assert [name for name, _ in search_parts(lists, lists.get, final, 4).hits] == [
        "a0",
        "b0",
        "a1",
        "b1",
    ]


def test_nothing_found_or_nothing_wanted_costs_no_final_stage():
    final = Final({"a": 1})
    assert search_parts([], lambda part: ["a"], final, 3).hits == []
    assert search_parts(["p", "q"], lambda part: [], final, 3).hits == []
    unwanted = search_parts(["p"], lambda part: ["a"], final, 0)
    assert unwanted.hits == [] and unwanted.left_out == 1 and final.calls == []


@pytest.mark.parametrize(
    ("options", "word"),
    [
        ({"k": -1}, "k must"),
        ({"k": 1, "per_part": 0}, "per_part"),
        ({"k": 1, "max_final": 1}, "no room"),
        ({"k": 1, "max_final": 3, "per_part": 2}, "no room"),
    ],
)
def test_impossible_settings_are_refused(options, word):
    with pytest.raises(ValueError, match=word):
        search_parts(["p", "q"], lambda part: ["a"], lambda candidates: [1.0], **options)


@pytest.mark.parametrize(("scores", "word"), [([1.0], "1 scores for 2"), ([1.0, math.nan], "NaN")])
def test_scores_that_cannot_be_used(scores, word):
    with pytest.raises(ValueError, match=word):
        search_parts(["p"], lambda part: ["a", "b"], lambda candidates: scores, 2)


def test_errors_of_both_stages_are_passed_on():
    def broken(_):
        raise OSError("gone")

    with pytest.raises(OSError, match="gone"):
        search_parts(["p"], broken, lambda candidates: [], 1)
    with pytest.raises(OSError, match="gone"):
        search_parts(["p"], lambda part: ["a"], broken, 1)


def test_fewer_items_in_the_benchmark():
    collection = benchmark.make(150, 3, 8)
    usual, once = (variant.run(collection) for variant in benchmark.SUITE.variants)
    assert usual.answers == once.answers and any(once.answers)
    assert once.final_items < usual.final_items
