import random

import pytest

from velopt.indexing.deletion_index import FuzzyVocabulary, baseline, optimized


def distance(a, b):
    """The textbook edit distance, as an independent judge."""
    row = list(range(len(b) + 1))
    for i, one in enumerate(a, 1):
        above, row[0] = row[0], i
        for j, other in enumerate(b, 1):
            above, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, above + (one != other))
    return row[-1]


def random_words(pick, count, longest=7):
    return ["".join(pick.choices("abc", k=pick.randrange(longest + 1))) for _ in range(count)]


def test_the_single_check_agrees_with_the_edit_distance():
    pick = random.Random(23)
    for _ in range(1500):
        a, b = random_words(pick, 2, 6)
        assert optimized.within_one_edit(a, b) is (distance(a, b) <= 1)
        assert baseline._within_one_edit(a, b) is (distance(a, b) <= 1)


@pytest.mark.parametrize("longest_indexed", [0, 1, 3, 4, 32])
def test_lookups_find_what_a_comparison_with_all_finds(longest_indexed):
    pick = random.Random(24)
    for _ in range(12):
        words = random_words(pick, 40)
        vocabulary = FuzzyVocabulary(words, longest_indexed=longest_indexed)
        words = list(dict.fromkeys(words))
        for asked in [*random_words(pick, 10, 9), "", *words[:3]]:
            expected = [word for word in words if distance(word, asked) <= 1]
            assert vocabulary.find(asked) == expected == baseline.find(words, asked)


def test_each_kind_of_edit():
    vocabulary = FuzzyVocabulary(["stone"])
    for asked in ("stone", "tone", "ston", "stne", "sstone", "stones", "store", "xtone"):
        assert vocabulary.find(asked) == ["stone"], asked
    for asked in ("sotne", "one", "stonesx", "", "xtonx"):
        assert vocabulary.find(asked) == [], asked


def test_forms_that_agree_by_chance_are_sorted_out():
    vocabulary = FuzzyVocabulary(["ab", "ba", "abab"])
    assert vocabulary.find("ab") == ["ab"]


def test_only_candidates_are_checked(monkeypatch):
    pick = random.Random(25)
    words = ["".join(pick.choices("abcdefghijklmnopqrstuvwxyz", k=8)) for _ in range(2000)]
    vocabulary = FuzzyVocabulary(words)
    checked = []
    check = optimized.within_one_edit
    monkeypatch.setattr(optimized, "within_one_edit", lambda a, b: checked.append(b) or check(a, b))
    assert words[7] in vocabulary.find(words[7][:3] + words[7][4:])
    assert len(checked) <= 5


def test_long_words_stay_out_of_the_index_and_are_still_found():
    long_word = "x" * 20 + "y" * 5000
    vocabulary = FuzzyVocabulary(["abc", "aab", long_word], longest_indexed=10)
    assert vocabulary.index_entries == 4 + 3  # "aab" has one form for its two equal letters
    assert vocabulary.find(long_word[1:]) == [long_word]
    assert vocabulary.find("abd") == ["abc"]
    edge = FuzzyVocabulary(["a" * 10, "a" * 11], longest_indexed=10)
    assert edge.find("a" * 10) == ["a" * 10, "a" * 11] == edge.find("a" * 11)
    assert edge.find("a" * 12) == ["a" * 11]


def test_empty_and_repeated_words():
    assert FuzzyVocabulary([]).find("a") == []
    vocabulary = FuzzyVocabulary(["b", "", "b", "ab"])
    assert len(vocabulary) == 3
    assert vocabulary.find("") == ["b", ""]
    with pytest.raises(ValueError, match="longest_indexed"):
        FuzzyVocabulary([], longest_indexed=-1)
