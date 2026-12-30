import json
import random
import weakref
import zlib

import pytest

from velopt.indexing.decode_once import baseline, score_decoded


def test_scores_are_those_of_term_by_term_access():
    pick = random.Random(20)
    for _ in range(100):
        records = [
            (number, {term: pick.uniform(-1, 1) for term in pick.sample("abcdefgh", 5)})
            for number in range(pick.randrange(8))
        ]
        query = {term: pick.uniform(-2, 2) for term in pick.sample("abcdefxyz", pick.randrange(7))}
        expected = baseline.score_each_term(query, records, dict)
        assert score_decoded(query, iter(records), dict) == expected


class Weights(dict):
    """A dictionary that can be observed."""


def test_each_record_is_decoded_once_and_let_go():
    decoded, most_alive = [], 0

    def decode(packed):
        nonlocal most_alive
        weights = Weights(a=packed, b=1.0)
        decoded.append(weakref.ref(weights))
        most_alive = max(most_alive, sum(ref() is not None for ref in decoded))
        return weights

    scores = score_decoded({"a": 1.0, "b": 2.0, "c": 3.0}, enumerate(range(50)), decode)
    assert scores == [(number, number + 2.0) for number in range(50)]
    assert len(decoded) == 50
    assert most_alive <= 2  # the new record and the one it replaces


def test_real_packed_records():
    records = [("a", zlib.compress(json.dumps({"x": 0.5, "y": None}).encode()))]
    scores = score_decoded(
        {"x": 2.0, "y": 1.0}, records, lambda data: json.loads(zlib.decompress(data))
    )
    assert scores == [("a", 1.0)]


def test_an_empty_query_decodes_nothing():
    fail = lambda _: pytest.fail("decoded")  # noqa: E731
    assert score_decoded({}, [(1, b"x"), (1, b"y")], fail) == [(1, 0.0), (1, 0.0)]
    assert score_decoded({"a": 1.0}, [], fail) == []


def test_a_damaged_record_is_reported():
    with pytest.raises(zlib.error):
        score_decoded({"a": 1.0}, [(1, b"no zlib")], zlib.decompress)
