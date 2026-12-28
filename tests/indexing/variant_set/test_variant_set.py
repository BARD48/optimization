import random

import pytest

from velopt.indexing.variant_set import VariantMatcher, baseline


@pytest.mark.parametrize("min_stem", [1, 2, 3, 5])
def test_the_pairs_are_those_of_the_pairwise_check(min_stem):
    pick = random.Random(min_stem)
    for _ in range(300):
        words, text = (
            ["".join(pick.choices("ab", k=pick.randrange(7))) for _ in range(pick.randrange(7))]
            for _ in range(2)
        )
        suffixes = ["".join(pick.choices("ab", k=pick.randint(1, 3))) for _ in range(3)]
        expected = baseline.matches(words, text, suffixes, min_stem)
        matcher = VariantMatcher(words, suffixes, min_stem)
        assert matcher.matches(text) == expected
        assert matcher.any(text) is bool(expected)


def test_the_ending_may_be_on_either_side():
    assert VariantMatcher(["apple"], ["s"]).matches(["apples"]) == {("apple", "apples")}
    assert VariantMatcher(["apples"], ["s"]).matches(["apple"]) == {("apples", "apple")}
    assert VariantMatcher(["walks"], ["s", "ed"]).matches(["walked"]) == set()


def test_the_stem_must_be_long_enough_in_both_directions():
    for word, other in (("ab", "abs"), ("abs", "ab")):
        assert not VariantMatcher([word], ["s"], min_stem=3).any([other])
        assert VariantMatcher([word], ["s"], min_stem=2).any([other])
    assert VariantMatcher(["ab"], ["s"], min_stem=3).any(["ab"])


def test_one_form_may_stand_for_several_words():
    matcher = VariantMatcher(["walk", "walks", "walk"], ["s", "ing"])
    assert matcher.matches(["walk", "walk"]) == {("walk", "walk"), ("walks", "walk")}


def test_empty_sides_and_streams():
    assert VariantMatcher([], ["s"]).matches(["a"]) == set()
    assert VariantMatcher(["abc"], []).matches(["abc", "abcs"]) == {("abc", "abc")}
    assert VariantMatcher(iter(["abc"]), iter(["s"])).matches(iter(["abcs"])) == {("abc", "abcs")}
    assert not VariantMatcher(["abc"], ["s"]).any([])


def test_the_text_is_not_compared_pair_by_pair():
    compared = []

    class Word(str):
        def startswith(self, *_):
            compared.append(self)
            return True

        endswith = startswith

    matcher = VariantMatcher(["apple", "pear"], ["s", "es"])
    assert matcher.matches([Word("pears"), Word("plums")]) == {("pear", "pears")}
    assert compared == []


def test_senseless_rules_are_refused():
    with pytest.raises(ValueError, match="empty"):
        VariantMatcher(["a"], ["s", ""])
    with pytest.raises(ValueError, match="min_stem"):
        VariantMatcher(["a"], ["s"], min_stem=0)
