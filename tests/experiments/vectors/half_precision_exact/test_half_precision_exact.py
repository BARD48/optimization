import math
import random
import struct

import pytest

from experiments.vectors.half_precision_exact import baseline, half_direct, half_like_text


def halves(data):
    return [value for (value,) in struct.iter_unpack("<e", data)]


@pytest.mark.parametrize("decimals", [0, 1, 3, 6, 9, 20])
def test_the_imitation_gives_the_bytes_of_the_text(decimals):
    pick = random.Random(decimals)
    values = [pick.gauss(0, 1) * 10.0 ** pick.randint(-8, 4) for _ in range(5000)]
    values = [value for value in values if abs(value) < 65000]
    values += [0.0, -0.0, 1e-9, -1e-9, 0.5, 1.5, 2.5, -0.5, 65504.0, 5e-324]
    assert half_like_text(values, decimals) == baseline.half_through_text(values, decimals)


def test_values_next_to_the_ties_of_both_roundings():
    pick, values = random.Random(1), []
    for _ in range(3000):
        exponent = pick.randint(-14, 3)
        tie = (1 + (pick.randrange(1024) + 0.5) / 1024) * 2.0**exponent
        decimal = (pick.randrange(10**6) + 0.5) / 10**6
        for middle in (tie, decimal):
            values += [middle, math.nextafter(middle, 0), math.nextafter(middle, 9), middle + 4e-7]
    text = baseline.half_through_text(values, 6)
    assert half_like_text(values, 6) == text
    direct = half_direct(values)
    assert direct != text
    # Rounding once is never further from the value than rounding twice.
    for value, one, two in zip(values, halves(direct), halves(text), strict=True):
        assert abs(one - value) <= abs(two - value)


def test_every_half_survives_when_there_are_enough_decimals():
    every = [struct.unpack("<e", struct.pack("<H", bits))[0] for bits in range(0x10000)]
    finite = [value for value in every if math.isfinite(value)]
    packed = struct.pack(f"<{len(finite)}e", *finite)
    assert half_direct(finite) == half_like_text(finite, 24) == packed


def test_limits_and_refusals():
    assert half_direct([]) == half_like_text([]) == baseline.half_through_text([]) == b""
    assert half_like_text([1, 2]) == half_direct([1, 2])
    for pack in (half_direct, half_like_text):
        for bad in (math.nan, math.inf, -math.inf, 65520.0, 1e300):
            with pytest.raises(ValueError):
                pack([1.0, bad])
    for decimals in (-1, 101, 2.0, True):
        with pytest.raises(ValueError, match="decimals"):
            half_like_text([1.0], decimals)
