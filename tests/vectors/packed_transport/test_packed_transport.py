import base64
import math
import random
import struct
from fractions import Fraction

import pytest

from velopt.bench.data import vectors
from velopt.vectors.packed_transport import baseline, pack_vectors, unpack_vectors
from velopt.vectors.packed_transport.optimized import KINDS


def patterns(letter, count, seed=1):
    """Random finite numbers of a type, found by their bits."""
    size, pick, found = struct.calcsize(f"<{letter}"), random.Random(seed), []
    while len(found) < count:
        (value,) = struct.unpack(f"<{letter}", pick.randbytes(size))
        if math.isfinite(value):
            found.append(value)
    return found


def test_the_layout_is_the_documented_one():
    payload = pack_vectors([[1.0, -2.0], [0.5, 0.0], [1.5, 3.0]], kind="f4")
    header = b"VPAK" + b"\x01" + b"f" + b"\0\0" + b"\x03\0\0\0" + b"\x02\0\0\0"
    assert payload[:16] == header and len(payload) == 16 + 6 * 4
    assert payload[16:24] == bytes.fromhex("0000803f 000000c0")
    assert pack_vectors([[1.0]], kind="f8")[16:] == bytes.fromhex("000000000000f03f")
    assert pack_vectors([[-2.0]], kind="f2")[16:] == bytes.fromhex("00c0")


@pytest.mark.parametrize("kind", list(KINDS))
@pytest.mark.parametrize("as_text", [False, True])
def test_numbers_of_the_type_come_back_exactly(kind, as_text):
    values = patterns(KINDS[kind], 600)
    batch = [values[n : n + 50] for n in range(0, 600, 50)] + [[0.0, -0.0] * 25]
    payload = pack_vectors(batch, kind=kind, as_text=as_text)
    result = unpack_vectors(payload, as_text=as_text, count=13, dims=50)
    assert repr(result) == repr(batch)
    assert unpack_vectors(bytearray(payload), as_text=as_text) == batch
    if as_text:
        assert payload.isascii() and base64.b64decode(payload) == pack_vectors(batch, kind=kind)


@pytest.mark.parametrize(("kind", "digits"), [("f4", 24), ("f2", 11)])
def test_other_numbers_are_rounded_once_to_the_nearest_with_ties_to_even(kind, digits):
    pick = random.Random(3)
    step = Fraction(1, 2 ** (digits - 1))
    values = [pick.uniform(1, 2) for _ in range(500)]
    values += [1 + float(step) * (n + 0.5) for n in range(100)]  # exactly between two numbers
    for value, stored in zip(
        values, unpack_vectors(pack_vectors([values], kind=kind))[0], strict=True
    ):
        assert Fraction(stored) == 1 + round((Fraction(value) - 1) / step) * step


def test_text_and_f8_agree():
    batch = vectors(5, 40)
    assert unpack_vectors(pack_vectors(batch, kind="f8")) == batch
    assert baseline.unpack_vectors(baseline.pack_vectors(batch)) == batch


def test_the_limits_of_each_type():
    largest = {"f2": 65504.0, "f4": (2 - 2**-23) * 2.0**127, "f8": (2 - 2**-52) * 2.0**1023}
    for kind, value in largest.items():
        assert unpack_vectors(pack_vectors([[value, -value]], kind=kind)) == [[value, -value]]
    for kind, value in (("f2", 65520.0), ("f2", 1e300), ("f4", 1e39), ("f8", 10**400)):
        with pytest.raises(ValueError, match=f"vector 1: a component does not fit into {kind}"):
            pack_vectors([[1.0], [value]], kind=kind)
    assert unpack_vectors(pack_vectors([[1e-300, 1e-8]], kind="f2")) == [[0.0, 0.0]]


@pytest.mark.parametrize("kind", list(KINDS))
def test_values_that_are_not_finite_are_refused_on_both_sides(kind):
    for bad in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError, match="vector 1"):
            pack_vectors([[1.0, 1.0], [1.0, bad]], kind=kind)
        payload = bytearray(pack_vectors([[1.0, 1.0], [1.0, 1.0]], kind=kind))
        code = struct.pack(f"<{KINDS[kind]}", bad)
        payload[-len(code) :] = code
        with pytest.raises(ValueError, match="vector 1"):
            unpack_vectors(payload)


def test_nothing_and_wrong_shapes():
    assert len(pack_vectors([])) == 16 and unpack_vectors(pack_vectors([])) == []
    assert unpack_vectors(pack_vectors([]), count=0, dims=5) == []
    for batch in ([[]], [[1.0], []], [[1.0], [1.0, 2.0]], [[], [1.0]]):
        with pytest.raises(ValueError):
            pack_vectors(batch)
    with pytest.raises(ValueError, match="kind"):
        pack_vectors([[1.0]], kind="f16")
    for wrong in ("1", None, [1.0], 1j):
        with pytest.raises(ValueError, match="does not fit"):
            pack_vectors([[wrong]])


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_truncation_and_every_addition(kind):
    payload = pack_vectors([[1.0, 2.0], [3.0, 4.0]], kind=kind)
    for end in range(len(payload)):
        with pytest.raises(ValueError):
            unpack_vectors(payload[:end])
    for more in (b"\0", payload):
        with pytest.raises(ValueError, match="expected"):
            unpack_vectors(payload + more)


def test_false_headers():
    good = pack_vectors([[1.0, 2.0]], kind="f4")
    for at, byte in (
        (0, 0),
        (4, 0),
        (4, 2),
        (5, ord("i")),
        (5, 0xFF),
        (6, 1),
        (8, 0),
        (8, 2),
        (12, 1),
    ):
        bad = bytearray(good)
        bad[at] = byte
        with pytest.raises(ValueError):
            unpack_vectors(bad)
    # Millions of vectors without components, or components without vectors, must not take memory.
    for count, dims in ((2**32 - 1, 0), (0, 2**32 - 1), (2**32 - 1, 2**32 - 1)):
        with pytest.raises(ValueError):
            unpack_vectors(good[:8] + struct.pack("<II", count, dims))


def test_expected_numbers():
    payload = pack_vectors([[1.0, 2.0]])
    with pytest.raises(ValueError, match="expected 2 vectors, got 1"):
        unpack_vectors(payload, count=2)
    with pytest.raises(ValueError, match="expected 3 components, got 2"):
        unpack_vectors(payload, dims=3)


def test_text_that_is_not_base64():
    text = pack_vectors([[1.0, 2.0]], as_text=True)
    for bad in (text[:-1], text[:4] + b"\n" + text[4:], b"*" * len(text), text[:-4]):
        with pytest.raises(ValueError):
            unpack_vectors(bad, as_text=True)
    with pytest.raises(ValueError):
        unpack_vectors(text)
