import random

import pytest

from velopt.indexing.bounded_mismatch import baseline, within_mismatches


def test_the_answer_is_that_of_the_full_count_for_every_limit():
    pick = random.Random(5)
    for _ in range(300):
        a = pick.choices("ab", k=pick.randrange(12))
        b = pick.choices("ab", k=len(a) if pick.random() < 0.5 else pick.randrange(12))
        exact = sum(x != y for x, y in zip(a, b, strict=False)) + abs(len(a) - len(b))
        for limit in range(15):
            assert within_mismatches(a, b, limit) is (exact <= limit)
            assert baseline.within_mismatches(a, b, limit) is (exact <= limit)
            assert within_mismatches(b, a, limit) is (exact <= limit)


class Element:
    """Differs from everything and counts how often it was asked."""

    asked = 0

    def __init__(self, differs=True):
        self.differs = differs

    def __ne__(self, other):
        Element.asked += 1
        return self.differs


@pytest.mark.parametrize("limit", [0, 1, 7])
def test_nothing_is_read_after_the_decision(limit):
    Element.asked = 0
    assert not within_mismatches([Element()] * 1000, [None] * 1000, limit)
    assert Element.asked == limit + 1


def test_lengths_alone_can_decide():
    Element.asked = 0
    assert not within_mismatches([Element()] * 10, [None] * 13, 2)
    assert Element.asked == 0
    assert within_mismatches([Element(False)] * 10, [None] * 13, 3)
    assert not within_mismatches([Element()], [None] * 4, 3)


@pytest.mark.parametrize(
    ("a", "b", "limit", "answer"),
    [
        ("", "", 0, True),
        ("a", "", 0, False),
        ("a", "", 1, True),
        (b"abc", bytearray(b"abd"), 1, True),
        ([None, None], [None, 0], 0, False),
        ((1, 2), [1.0, 2.0], 0, True),
    ],
)
def test_small_and_mixed_sequences(a, b, limit, answer):
    assert within_mismatches(a, b, limit) is answer


def test_a_mismatch_may_be_any_true_value_and_errors_are_passed_on():
    class Odd:
        def __ne__(self, other):
            if other is None:
                raise RuntimeError("cannot compare")
            return "yes"

    assert not within_mismatches([Odd()], [1], 0)
    assert within_mismatches([Odd()], [1], 1)
    with pytest.raises(RuntimeError, match="cannot compare"):
        within_mismatches([Odd()], [None], 0)


def test_a_negative_limit_is_refused():
    with pytest.raises(ValueError, match="negative"):
        within_mismatches("a", "a", -1)
