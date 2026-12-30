import json
import math
import random
import struct
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

import pytest

from velopt.serialization.deterministic_numbers import baseline, format_number, format_numbers


def bits(value):
    return struct.pack("<d", value)


def patterns(count, seed=1):
    pick, found = random.Random(seed), []
    while len(found) < count:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            found.append(value)
    return found


EDGES = [0.0, -0.0, 1.0, -1.5, 0.1, 5e-324, 1.7976931348623157e308, 2.0**53, 1e16, 1e15, 1e-4, 1e-5]


def test_any_float_reads_back_bit_by_bit():
    values = EDGES + patterns(20_000)
    texts = format_numbers(values)
    assert all(bits(float(text)) == bits(value) for text, value in zip(texts, values, strict=True))
    assert texts == [format_number(value) for value in values]
    assert json.loads("[" + ",".join(texts) + "]") == values


def test_the_text_is_the_shortest():
    for value in patterns(500, seed=2):
        text = format_number(value)
        digits = text.split("e")[0].strip("-").replace(".", "").strip("0")
        assert len(digits) == 1 or float(f"{value:.{len(digits) - 2}e}") != value


@pytest.mark.parametrize("decimals", [0, 1, 2, 6, 20, 100])
def test_fixed_decimals_round_half_to_even_on_the_exact_value(decimals):
    values = [*EDGES, 2.675, 0.5, 1.5, 2.5, 0.125, 0.375, 1.005, -0.5, -1e-9, *patterns(200, 3)]
    with localcontext() as context:
        context.prec = 500
        for value in values:
            exact = Decimal(value).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_EVEN)
            assert format_number(value, decimals=decimals) == format(exact, "f")


def test_equal_values_agree_whatever_they_came_as():
    class Named(float):
        def __repr__(self):
            return "Named()"

        __str__ = __repr__

    class Count(int):
        pass

    assert {format_number(v) for v in (1, 1.0, Named(1), Count(1))} == {"1.0"}
    assert format_number(-(2**53)) == "-9007199254740992.0"
    assert format_number(10**22) == format_number(1e22) == "1e+22"
    assert format_number(3, decimals=2) == format_number(Named(3), decimals=2) == "3.00"


def test_negative_zero_is_kept_or_not():
    def without(value, **options):
        return format_number(value, keep_negative_zero=False, **options)

    assert format_number(-0.0) == "-0.0" and without(-0.0) == without(0.0) == without(0) == "0.0"
    assert format_number(-0.0, decimals=0) == "-0" and without(-0.0, decimals=0) == "0"
    assert format_number(-0.004, decimals=2) == "-0.00" and without(-0.004, decimals=2) == "0.00"
    assert without(-0.005001, decimals=2) == "-0.01"
    assert without(-10.0) == "-10.0" and without(-1e-300) == "-1e-300" and without(-0.5) == "-0.5"
    for value in patterns(2000, 4):
        assert without(value) == format_number(value)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 2**53 + 1, 10**400, -(10**400)])
def test_values_without_an_agreed_text(value):
    for options in ({}, {"decimals": 3}):
        with pytest.raises(ValueError):
            format_number(value, **options)
        with pytest.raises(ValueError):
            format_numbers([1.0, value], **options)


@pytest.mark.parametrize("value", [True, False, None, "1.0", b"1", Decimal(1), 1j])
def test_other_types(value):
    with pytest.raises(TypeError):
        format_number(value)
    with pytest.raises(TypeError):
        format_numbers([value])


def test_options():
    for decimals in (-1, 101, 2.0, True, "2"):
        with pytest.raises(ValueError):
            format_number(1.0, decimals=decimals)
        with pytest.raises(ValueError):
            format_numbers([], decimals=decimals)
    assert format_numbers([]) == [] and format_numbers(iter([1, 2])) == ["1.0", "2.0"]


def test_the_habits_read_back_but_do_not_agree():
    texts = {baseline.format_number(0.1, habit) for habit in range(len(baseline.HABITS))}
    assert len(texts) == 3 and {float(text) for text in texts} == {0.1}
    assert baseline.format_numbers([0.1] * 3) != format_numbers([0.1] * 3)
