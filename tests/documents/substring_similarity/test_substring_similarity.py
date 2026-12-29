import random
import sys
from difflib import SequenceMatcher

import pytest

from velopt.bench.data import text
from velopt.documents.substring_similarity import baseline, matching_blocks, optimized, similarity
from velopt.documents.substring_similarity.benchmark import edited


def same_as_the_matcher(a, b):
    assert matching_blocks(a, b) == baseline.matching_blocks(a, b), (a, b)
    assert similarity(a, b) == baseline.similarity(a, b), (a, b)


@pytest.mark.parametrize("batch_from", [1, 3, 32])
def test_thousands_of_random_pairs_with_many_ties(monkeypatch, batch_from):
    # A low threshold sends short texts through the search that rules out positions in batches.
    monkeypatch.setattr(optimized, "_BATCH_FROM", batch_from)
    draw = random.Random(batch_from)
    for number in range(1500):
        letters = ("ab", "abc", "a b\n")[number % 3]
        a = "".join(draw.choices(letters, k=draw.randrange(30)))
        b = "".join(draw.choices(letters, k=draw.randrange(30)))
        same_as_the_matcher(a, b)


def test_long_repetitive_and_related_texts():
    draw = random.Random(4)
    for _ in range(12):
        unit = "".join(draw.choices("abc", k=draw.randint(1, 12)))
        a = unit * draw.randint(1, 300 // len(unit))
        b = list(a)
        for _ in range(draw.randint(0, 4)):
            at = draw.randrange(len(b) + 1)
            b[at : at + draw.randrange(3)] = draw.choices("abcd", k=draw.randrange(3))
        same_as_the_matcher(a, "".join(b))
        same_as_the_matcher("".join(b), a[len(a) // 3 :])
    page = text(150)
    for every in (37, 300, len(page)):
        same_as_the_matcher(page, edited(page, every))
        same_as_the_matcher(page, page[every // 2 :] + page[: every // 2])
    for twice in (page[:700] * 2, "x" * 400):
        same_as_the_matcher(twice, twice[1:])
        same_as_the_matcher(twice[:-1], twice)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("", ""),
        ("", "x"),
        ("x", ""),
        ("x", "x"),
        ("é", "e\u0301"),
        ("şğü İı" * 60, "şğü Iİ" * 60),
        ("日本語のテキスト。" * 40, "日本語の文章。" * 50),
        ("\U0001f600a\ud800b" * 50, "\U0001f601a\ud800b" * 50),
        ("a\x00b" * 50, "ab\x00" * 50),
    ],
)
def test_unicode_and_empty_texts(a, b):
    same_as_the_matcher(a, b)


def block_total(a, b, rank):
    """The definition with a free choice among blocks of equal length; slow."""
    best, places = 0, []
    for i in range(len(a)):
        for j in range(len(b)):
            size = 0
            while i + size < len(a) and j + size < len(b) and a[i + size] == b[j + size]:
                size += 1
            if size > best:
                best, places = size, [(i, j)]
            elif size == best and size:
                places.append((i, j))
    if not best:
        return 0
    i, j = min(places, key=rank)
    left = block_total(a[:i], b[:j], rank)
    return left + best + block_total(a[i + best :], b[j + best :], rank)


def total(a, b):
    return sum(block.size for block in matching_blocks(a, b))


def test_another_tie_rule_would_give_another_number():
    a, b = "aba", "aa"
    assert block_total(a, b, rank=lambda at: at) == total(a, b)
    assert block_total(a, b, rank=lambda at: (at[0], -at[1])) != total(a, b)


@pytest.mark.parametrize(("a", "b"), [("aaa", "abaa"), ("bbb", "babb")])
def test_cutting_common_ends_first_would_give_another_number(a, b):
    def shared(x, y):
        n = 0
        while n < min(len(x), len(y)) and x[n] == y[n]:
            n += 1
        return n

    head, tail = shared(a, b), shared(a[::-1], b[::-1])
    without_head = head + total(a[head:], b[head:])
    without_tail = tail + total(a[: len(a) - tail], b[: len(b) - tail])
    assert (without_head, without_tail) != (total(a, b),) * 2
    same_as_the_matcher(a, b)


def test_the_matchers_default_setting_would_be_wrong_here():
    repeated = "ab" * 200
    assert SequenceMatcher(None, repeated, "b" + repeated).ratio() == 0.0
    assert similarity(repeated, "b" + repeated) > 0.99


class Counting(str):
    searches = 0

    def find(self, *arguments):
        Counting.searches += 1
        return super().find(*arguments)


def test_long_equal_stretches_need_few_searches():
    page = text(20_000)
    other = page[: len(page) // 2] + "#" + page[len(page) // 2 + 1 :]
    Counting.searches = 0
    assert similarity(page, Counting(other)) == 1 - 1 / len(page)
    assert Counting.searches < 200


def test_many_blocks_need_no_recursion():
    a, b = "ab" * 150, "ac" * 150  # 150 blocks, each region inside the one before
    depth, frame = 0, sys._getframe()
    while frame:
        depth, frame = depth + 1, frame.f_back
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(depth + 40)
    try:
        blocks = matching_blocks(a, b)
    finally:
        sys.setrecursionlimit(limit)
    assert len(blocks) == 151
