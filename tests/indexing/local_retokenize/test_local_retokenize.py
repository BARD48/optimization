import random
import re

import pytest

from velopt.indexing.local_retokenize import TokenChange, TokenizedText, baseline

PATTERNS = [
    (r"\w+", 1),
    (r"\w+|[^\w\s]", 1),
    (r"\d+(?:\.\d+)?|\w+|[^\w\s]", 2),
    (r"a{3}|b+|\d", 1),
    (r"(?s:...)", 0),
    (r"[a1]+(?=b)|b", 1),
]


@pytest.mark.parametrize(("pattern", "reach"), PATTERNS)
def test_random_edits_end_like_a_full_scan(pattern, reach):
    pick = random.Random(14)
    document = TokenizedText("", pattern, reach=reach)
    values = []
    for step in range(1200):
        length = len(document.text)
        start = pick.randrange(length + 1) if step % 5 == 0 else min(length, start_near(pick))
        end = min(length, start + pick.choice([0, 0, 0, 1, 2, 9]))
        change = document.edit(start, end, "".join(pick.choices("ab1. ", k=pick.randrange(5))))
        full = baseline.Retokenized(document.text, pattern)
        assert document.spans() == full.spans()
        assert len(document) == len(full)
        new = [document.text[first:last] for first, last in change.added]
        values[change.index : change.index + change.removed] = new
        assert values == document.tokens()


def start_near(pick):
    return pick.randrange(40, 60)


def test_an_edit_scans_only_its_surroundings():
    document = TokenizedText("word " * 10_000, r"\w+")
    for place in (25_000, 25_001, 25_001, 0, 49_990):
        change = document.edit(place, place, "x")
        assert len(change.added) <= 2 and change.removed <= 2
        assert document._tail == [] or len(document._head) <= place // 5 + 1
    assert document.spans() == baseline.Retokenized(document.text, r"\w+").spans()


def test_the_scan_stops_where_old_and_new_tokens_coincide():
    chunks = TokenizedText("abcdefghijkl", "...")
    assert chunks.edit(1, 1, "XYZ") == TokenChange(0, 1, ((0, 3), (3, 6)))
    assert chunks.tokens() == ["aXY", "Zbc", "def", "ghi", "jkl"]
    assert len(chunks.edit(0, 1, "").added) == 4  # one less: every border behind it moves


def test_joining_and_splitting_words():
    document = TokenizedText("ab cd ef", r"\w+")
    assert document.edit(2, 3, "") == TokenChange(0, 2, ((0, 4),))
    assert document.tokens() == ["abcd", "ef"]
    assert document.edit(2, 2, " ") == TokenChange(0, 1, ((0, 2), (3, 5)))
    assert document.edit(0, 8, "") == TokenChange(0, 3, ())
    assert len(document) == 0 and document.text == ""


def test_a_token_longer_than_its_visible_end_needs_the_reach():
    pattern = r"\d+(?:\.\d+)?|\w+|[^\w\s]"
    document = TokenizedText("12. x", pattern, reach=2)
    assert document.edit(3, 3, "5").added == ((0, 4),)
    assert document.tokens() == ["12.5", "x"]


@pytest.mark.parametrize("place", [(-1, 0), (0, 4), (2, 1), (4, 4)])
def test_places_outside_the_text_are_refused(place):
    document = TokenizedText("a b", r"\w")
    with pytest.raises(ValueError, match="not a part"):
        document.edit(*place, "c")
    assert document.text == "a b" and document.tokens() == ["a", "b"]


def test_an_empty_token_is_refused_and_changes_nothing():
    with pytest.raises(ValueError, match="empty token"):
        TokenizedText("a b", r"\w*")
    document = TokenizedText("aa b", re.compile(r"\w+|(?=!)"))
    with pytest.raises(ValueError, match="empty token at 4"):
        document.edit(2, 2, " c!")
    assert document.text == "aa b" and document.tokens() == ["aa", "b"]
    assert document.edit(2, 2, " c").added == ((0, 2), (3, 4))
    with pytest.raises(ValueError, match="reach"):
        TokenizedText("", r"\w+", reach=-1)
