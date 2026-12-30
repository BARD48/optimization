import random

import pytest

from velopt.indexing.bound_cascade import baseline, best_match, optimized, similar_pairs
from velopt.indexing.bound_cascade.optimized import (
    character_bound,
    characters,
    length_bound,
    similarity,
)


def strings(pick, count, letters="abc", longest=9):
    return ["".join(pick.choices(letters, k=pick.randrange(longest + 1))) for _ in range(count)]


@pytest.mark.parametrize("letters", ["ab", "abcdefg", "aé\U0001f600 "])
def test_no_bound_is_below_the_exact_value(letters):
    pick = random.Random(1)
    for _ in range(1500):
        a, b = strings(pick, 2, letters, 14)
        exact = similarity(a, b)
        by_characters = character_bound(characters(a), characters(b))
        assert exact <= by_characters <= length_bound(len(a), len(b)) <= 1


def test_the_character_bound_counts_repetitions():
    assert character_bound(characters("aab"), characters("abb")) == pytest.approx(4 / 6)
    assert character_bound(characters("abc"), characters("cba")) == 1
    assert character_bound(characters(""), characters("")) == 1 == similarity("", "")


@pytest.mark.parametrize("threshold", [0, 0.3, 0.5, 2 / 3, 0.8, 1])
def test_pairs_are_those_of_the_full_comparison(threshold):
    pick = random.Random(2)
    for count in (0, 1, 2, 25):
        items = strings(pick, count)
        result = similar_pairs(items, threshold)
        assert result.pairs == baseline.similar_pairs(items, threshold).pairs
        assert result.exact <= count * (count - 1) // 2


@pytest.mark.parametrize("minimum", [0, 0.5, 0.75, 1])
def test_the_best_is_that_of_the_full_comparison(minimum):
    pick = random.Random(3)
    for _ in range(200):
        candidates = strings(pick, pick.randrange(12))
        query = strings(pick, 1)[0]
        result = best_match(query, candidates, minimum)
        expected = baseline.best_match(query, candidates, minimum)
        assert (result.index, result.score) == (expected.index, expected.score)


def test_hopeless_pairs_are_never_compared_exactly(monkeypatch):
    compared = []

    class Counting(optimized.SequenceMatcher):
        def ratio(self):
            compared.append((self.a, self.b))
            return super().ratio()

    monkeypatch.setattr(optimized, "SequenceMatcher", Counting)
    items = ["aaaa", "bbbb", "aaaaaaaaaaaaaaaaaaa", "aaab", "cccc"]
    found = similar_pairs(items, 0.7)
    assert [pair[:2] for pair in found.pairs] == [(0, 3)]
    assert compared == [("aaab", "aaaa")] and found.exact == 1

    compared.clear()
    best = best_match("bbbb", items)
    assert (best.index, best.score, best.exact) == (1, 1.0, 1)
    assert compared == [("bbbb", "bbbb")]


def test_of_equal_scores_the_first_wins():
    assert best_match("ab", ["xa", "ax", "ab", "ab"]).index == 2
    assert best_match("ab", ["zz", "yy"]) == optimized.BestMatch(0, 0.0, 1)


def test_nothing_good_enough():
    assert best_match("ab", ["xy"], 0.5) == optimized.BestMatch(None, 0.0, 0)
    assert best_match("ab", []) == optimized.BestMatch(None, 0.0, 0)


def test_long_strings_do_not_fall_into_the_shortcut_of_difflib():
    a, b = "ab" * 150, "ba" * 150
    assert similar_pairs([a, b], 0.9).pairs == [(0, 1, similarity(b, a))]


@pytest.mark.parametrize("limit", [-0.1, 1.1, float("nan")])
def test_an_impossible_limit_is_refused(limit):
    with pytest.raises(ValueError, match="between 0 and 1"):
        similar_pairs(["a"], limit)
    with pytest.raises(ValueError, match="between 0 and 1"):
        best_match("a", ["a"], limit)
