import random
import re

import pytest

from velopt.serialization.cheap_unit_bound import CheapBound
from velopt.serialization.cheap_unit_bound.baseline import ExactLimit

PIECE = re.compile(r"\w{1,3}|\S")


def count(text):
    return len(PIECE.findall(text))


def texts(seed, number, alphabet="abcdefg çğş  .,"):
    pick = random.Random(seed)
    return ["".join(pick.choices(alphabet, k=pick.randint(0, 400))) for _ in range(number)]


def test_never_accepts_what_counting_refuses_and_counts_little():
    bound = CheapBound(60, count, margin=0.15)
    bound.calibrate("mixed", texts(1, 300))
    exact = ExactLimit(60, count)
    verdicts = [(bound.check(t, "mixed"), exact.check(t, "mixed").fits) for t in texts(2, 500)]
    assert all(fits or not mine.fits for mine, fits in verdicts)
    assert sum(mine.fits == fits for mine, fits in verdicts) == len(verdicts)
    assert sum(mine.counted is not None for mine, _ in verdicts) < len(verdicts) * 0.8
    assert any(mine.counted is None and mine.fits for mine, _ in verdicts)


def test_an_unknown_kind_is_counted():
    calls = []
    bound = CheapBound(5, lambda t: calls.append(t) or count(t))
    assert bound.check("abc", "new").counted == 1 and calls == ["abc"]
    assert bound.byte_limit("new") is None and not bound.ratios


def test_edges_and_bytes():
    bound = CheapBound(10, lambda t: len(t), margin=0)
    bound.calibrate("k", ["abcd"])
    assert bound.byte_limit("k") == 10
    assert bound.check("x" * 10, "k").counted is None
    assert not bound.check("x" * 11, "k").fits
    assert bound.check("", "k").fits
    assert bound.check("éé", "k").size == 4


def test_the_overhead_is_not_scaled():
    bound = CheapBound(20, lambda t: 5 + len(t), margin=0, overhead=5)
    bound.calibrate("k", ["a", "abcdef"])
    assert bound.ratios["k"] == (1.0, 1.0) and bound.byte_limit("k") == 15
    assert bound.check("a" * 15, "k").fits and not bound.check("a" * 16, "k").fits


def test_an_audit_that_finds_worse_tightens_the_bound():
    bound = CheapBound(20, lambda t: len(t.split()), margin=0)
    bound.calibrate("k", ["abc abc abc"])
    before = bound.byte_limit("k")
    assert not bound.audit("abc abc abc", "k")
    assert bound.audit("a a a a a a", "k")
    assert bound.byte_limit("k") < before
    with pytest.raises(KeyError):
        bound.audit("x", "other")


def test_bad_arguments():
    for options in ({"limit": -1}, {"limit": 1, "margin": -0.1}, {"limit": 1, "overhead": -1}):
        with pytest.raises(ValueError):
            CheapBound(count=count, **options)
    with pytest.raises(ValueError):
        CheapBound(1, count).calibrate("k", [""])
