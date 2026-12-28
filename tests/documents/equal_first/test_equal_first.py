import random
from difflib import SequenceMatcher

import pytest

from velopt.bench.data import text
from velopt.documents.equal_first import baseline, optimized, text_similarity


def copy(value):
    return "".join(list(value))


def test_the_number_is_the_matchers_for_random_pairs():
    draw = random.Random(6)
    for _ in range(400):
        a = "".join(draw.choices("abc ", k=draw.randrange(12)))
        b = copy(a) if draw.random() < 0.3 else "".join(draw.choices("abc ", k=draw.randrange(12)))
        assert text_similarity(a, b) == baseline.text_similarity(a, b)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("", ""),
        ("", "x"),
        ("x", ""),
        ("x", "x"),
        ("x", "y"),
        ("a" * 300, "a" * 300),
        ("a" * 300, "a" * 299),
        ("ab" * 150, "ba" * 150),
        ("é", "e\u0301"),
        ("Page", "page"),
        ("a b", "a  b"),
        (text(60), text(60, seed=2)),
    ],
)
def test_the_number_is_the_matchers_for_hard_pairs(a, b):
    assert text_similarity(a, copy(b)) == baseline.text_similarity(a, copy(b))


def test_equal_and_empty_texts_never_reach_the_matcher(monkeypatch):
    calls = []

    def counting(*arguments, **options):
        calls.append(1)
        return SequenceMatcher(*arguments, **options)

    monkeypatch.setattr(optimized, "SequenceMatcher", counting)
    page = text(5000)
    assert text_similarity(page, copy(page)) == 1.0
    assert text_similarity("", "") == 1.0
    assert text_similarity(page, "") == text_similarity("", page) == 0.0
    assert calls == []
    assert 0 < text_similarity("page one", "page two") < 1
    assert calls == [1]


def test_only_equal_texts_score_one():
    page = text(40)
    for changed in (page + " ", page[:-1], page.swapcase(), page[1:] + page[:1]):
        assert text_similarity(page, changed) < 1.0


def test_the_matchers_default_setting_would_be_wrong_here():
    repeated = "ab" * 200
    shifted = "b" + repeated
    assert SequenceMatcher(None, repeated, shifted).ratio() == 0.0
    assert text_similarity(repeated, shifted) > 0.99
    assert baseline.text_similarity(repeated, shifted) > 0.99
