import random

import pytest

from velopt.indexing.collapse_duplicates import baseline, benchmark, distinct_first_k


def second(item):
    return item[1]


def test_against_a_comparison_of_all_texts():
    pick = random.Random(1)
    for _ in range(200):
        items = [
            (n, pick.choice(["a", "b", "c c", "c  c", "d", "e"])) for n in range(pick.randrange(20))
        ]
        k = pick.randrange(7)
        order = []
        for _, text in items:
            if text.split() not in order:
                order.append(text.split())
        found = distinct_first_k(iter(items), k, text=second)
        assert [second(one.item).split() for one in found] == order[:k]
        assert len(found) == min(k, len(order))
        for one in found:
            same = [item for item in items if second(item).split() == second(one.item).split()]
            assert one.copies == same and one.item is same[0]


def test_copies_behind_the_last_place_are_still_noted():
    items = [(1, "a"), (2, "b"), (3, "c"), (4, "a"), (5, "b"), (6, "a")]
    found = distinct_first_k(items, 2, text=second)
    assert [[number for number, _ in one.copies] for one in found] == [[1, 4, 6], [2, 5]]


@pytest.mark.parametrize(
    ("left", "right", "same"),
    [
        ("a b", " a\t\n b ", True),
        ("a b", "a\u00a0b", True),
        ("caf\u00e9", "cafe\u0301", True),
        ("", " \n", True),
        ("a b", "ab", False),
        ("US", "us", False),
        ("cafe", "café", False),
        ("valid 2024", "valid 2025", False),
        ("x²", "x2", False),
        ("\ud800", "\ud801", False),
    ],
)
def test_what_counts_as_the_same_text(left, right, same):
    found = distinct_first_k([(1, left), (2, right)], 5, text=second)
    assert (len(found) == 1) is same


def test_the_text_is_asked_for_once_per_item():
    asked = []

    def text(item):
        asked.append(item)
        return "same"

    (only,) = distinct_first_k(range(10), 3, text=text)
    assert asked == list(range(10)) and only.item == 0 and only.copies == asked


def test_nothing_in_and_nothing_wanted():
    assert distinct_first_k([], 3, text=str) == []
    assert distinct_first_k(["a"], 0, text=str) == []
    with pytest.raises(ValueError, match="negative"):
        distinct_first_k(["a"], -1, text=str)


def test_errors_are_passed_on():
    with pytest.raises(KeyError):
        distinct_first_k([{}], 1, text=lambda item: item["text"])


def test_all_places_are_used_for_different_texts():
    lists = benchmark.make(4, 80)
    usual, distinct = (variant.run(lists) for variant in benchmark.SUITE.variants)
    assert [len(texts) for texts in distinct.texts] == [benchmark.K] * 4
    assert usual.places == distinct.places == 4 * benchmark.K
    assert sum(map(len, usual.texts)) < usual.places
    assert [one.item for one in baseline.first_k("aab", 2, text=str)] == ["a", "a"]
