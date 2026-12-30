import json
import math
import random
import struct
from decimal import Decimal

import pytest

from velopt.vectors.vector_text import baseline, optimized, vector_text


def patterns(count, seed=1):
    pick, found = random.Random(seed), []
    while len(found) < count:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            found.append(value)
    return found


@pytest.mark.parametrize("decimals", [None, 0, 1, 6, 17, 100])
def test_the_text_is_that_of_single_components(decimals):
    values = [0.0, -0.0, 0.5, 2.5, 1e16, 1e-5, 1e22, 5e-324, -1.7976931348623157e308, 0.1]
    for vector in (values, patterns(300), [], [1.5]):
        expected = baseline.vector_text(vector, decimals=decimals)
        assert vector_text(vector, decimals=decimals) == expected
        assert vector_text(tuple(vector), decimals=decimals) == expected


def test_exact_text_reads_back_bit_by_bit():
    vector = patterns(2000, 2)
    result = json.loads(vector_text(vector))
    assert struct.pack("<2000d", *result) == struct.pack("<2000d", *vector)


def test_integers_and_subclasses_are_written_like_floats():
    class Odd(float):
        def __repr__(self):
            return "odd"

    assert vector_text([1, -2, 0, 2**60, Odd(1.5)]) == "[1.0,-2.0,0.0,1.152921504606847e+18,1.5]"
    assert vector_text([1, Odd(-0.0)], decimals=2) == "[1.00,-0.00]"
    assert vector_text([Odd(-0.0)]) == "[-0.0]"


@pytest.mark.parametrize("decimals", [None, 6])
def test_values_that_have_no_text(decimals):
    for bad in (math.nan, math.inf, -math.inf, 10**400):
        for vector in ([bad], [1.0, bad], [1, bad, 2.0]):
            with pytest.raises(ValueError):
                vector_text(vector, decimals=decimals)
    for bad in (True, None, "1.0", Decimal(1), 1j, [1.0]):
        with pytest.raises(TypeError):
            vector_text([1.0, bad], decimals=decimals)


def test_wrong_decimals():
    for decimals in (-1, 101, 2.0, True, "6"):
        with pytest.raises(ValueError, match="decimals"):
            vector_text([1.0], decimals=decimals)


def test_the_cache_of_templates_is_bounded():
    for size in range(100):
        assert vector_text([0.5] * size, decimals=1) == "[" + ",".join(["0.5"] * size) + "]"
    assert optimized._template.cache_info().currsize <= 32
