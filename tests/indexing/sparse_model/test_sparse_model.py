import math
import random
import struct
import zlib

import pytest

from velopt.indexing.sparse_model import SparseLinear, SparseModelError, optimized
from velopt.indexing.sparse_model.baseline import DictLinear


def random_model(pick, count):
    names = {"".join(pick.choices("abcdé ", k=pick.randrange(6))) for _ in range(count)}
    return {name: pick.choice([0.0, pick.gauss(0, 3)]) for name in names}


def test_scores_are_the_same_to_the_last_digit_before_and_after_storing():
    pick = random.Random(26)
    for count in (0, 1, 2, 50):
        for _ in range(20):
            weights, bias = random_model(pick, count), pick.gauss(0, 1)
            plain = DictLinear(weights, bias)
            model = SparseLinear.from_weights(weights, bias)
            stored = SparseLinear.from_bytes(model.to_bytes())
            assert len(stored) == len(model) == sum(weight != 0 for weight in weights.values())
            names = [*weights, "unknown", "zzz", "a"]
            for features in (
                pick.choices(names, k=10),
                {name: pick.uniform(-2, 2) for name in pick.sample(names, len(names) // 2)},
                [],
            ):
                expected = plain.score(features)
                assert model.score(features) == stored.score(features) == expected
                assert model.decide(features) == stored.decide(features) == plain.decide(features)


def test_features_may_be_names_values_or_a_stream():
    model = SparseLinear.from_weights({"a": 1.0, "b": -2.0}, 0.5)
    assert model.score(["a", "a", "x"]) == 2.5 == model.score(iter(["a", "a"]))
    assert model.score({"a": 2, "b": 0.5}) == 1.5
    assert not SparseLinear.from_weights({}).decide(["a"])


def test_every_cut_and_every_changed_byte_is_noticed():
    data = SparseLinear.from_weights({"a": 1.0, "b": 2.0}, 0.25).to_bytes()
    for length in range(len(data)):
        with pytest.raises(SparseModelError):
            SparseLinear.from_bytes(data[:length])
    for place in range(len(data)):
        damaged = bytearray(data)
        damaged[place] ^= 0x10
        with pytest.raises(SparseModelError):
            SparseLinear.from_bytes(bytes(damaged))
    with pytest.raises(SparseModelError, match="bytes, not"):
        SparseLinear.from_bytes(data + b"\0")


def test_another_version_is_named():
    data = bytearray(SparseLinear.from_weights({"a": 1.0}).to_bytes()[:-4])
    data[4:6] = struct.pack("<H", 2)
    data += struct.pack("<I", zlib.crc32(data))
    with pytest.raises(SparseModelError, match="version 2 is not supported"):
        SparseLinear.from_bytes(bytes(data))


def test_the_stored_form_never_changes_unnoticed():
    """Models are kept in files: this layout and this hash are a promise."""
    data = SparseLinear.from_weights({"word": 1.5}, -1.0).to_bytes()
    body = struct.pack("<4sHxxdQQd", b"VSLM", 1, -1.0, 1, 0x958EC7D727CFA44A, 1.5)
    assert data == body + struct.pack("<I", zlib.crc32(body))


def test_numbers_that_are_not_finite_and_equal_hashes_are_refused(monkeypatch):
    for weights, bias in (({"a": math.nan}, 0.0), ({"a": math.inf}, 0.0), ({}, math.inf)):
        with pytest.raises(ValueError, match="finite"):
            SparseLinear.from_weights(weights, bias)
    monkeypatch.setattr(optimized, "_hash", len)
    with pytest.raises(ValueError, match="same hash"):
        SparseLinear.from_weights({"a": 1.0, "b": 0.0})
