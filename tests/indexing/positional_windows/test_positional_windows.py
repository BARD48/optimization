import random

import pytest

from velopt.indexing.positional_windows import baseline, find_similar_windows, optimized


@pytest.mark.parametrize("letters", ["ab", "abcdefgh"])
def test_the_result_is_that_of_the_full_scan(letters):
    pick = random.Random(len(letters))
    for _ in range(150):
        text = pick.choices(letters, k=pick.randrange(40))
        patterns = [
            pick.choices(letters + "z", k=pick.randint(1, 6)) for _ in range(pick.randrange(4))
        ]
        for allowed in range(8):
            expected = baseline.find_similar_windows(text, patterns, allowed)
            assert find_similar_windows(text, patterns, allowed) == expected


def test_windows_at_both_ends_are_found_and_none_beyond():
    text = ["a", "b", "c"]
    assert find_similar_windows(text, [["a", "x"], ["x", "c"]], 1) == [(0, 0, 1), (1, 1, 1)]
    assert find_similar_windows(text, [["x", "a"], ["c", "x"]], 1) == []
    assert find_similar_windows(text, [text], 0) == [(0, 0, 0)]
    assert find_similar_windows(text, [[*text, "d"]], 3) == []


def test_every_window_counts_when_all_words_may_differ():
    text = ["a", "b", "c", "d"]
    assert find_similar_windows(text, [["x", "y"]], 2) == [(0, 0, 2), (0, 1, 2), (0, 2, 2)]
    assert find_similar_windows(text, [["x", "y"]], 1) == []


def test_only_windows_with_a_rare_word_are_compared():
    compared = []

    class Words(list):
        def __getitem__(self, item):
            compared.append(item)
            return super().__getitem__(item)

    text = Words(["the"] * 5000)
    list.__setitem__(text, 2500, "needle")
    pattern = ["the", "the", "needle", "the"]
    assert find_similar_windows(text, [pattern], 0) == [(0, 2498, 0)]
    assert len(compared) == 1


def test_tuples_repeated_patterns_and_empty_text():
    assert find_similar_windows((), [["a"]], 0) == []
    assert find_similar_windows(("a", "a"), [("a",), ("a",)], 0) == [
        (0, 0, 0),
        (0, 1, 0),
        (1, 0, 0),
        (1, 1, 0),
    ]
    assert find_similar_windows(["a"], [], 0) == []


def test_impossible_questions_are_refused():
    with pytest.raises(ValueError, match="negative"):
        find_similar_windows(["a"], [["a"]], -1)
    with pytest.raises(ValueError, match="at least one word"):
        find_similar_windows(["a"], [["a"], []], 0)


def test_a_hit_says_which_pattern_where_and_how_different():
    hit = find_similar_windows(["a", "b"], [["a", "c"]], 1)[0]
    assert isinstance(hit, optimized.SimilarWindow)
    assert (hit.pattern, hit.start, hit.differences) == (0, 0, 1)
