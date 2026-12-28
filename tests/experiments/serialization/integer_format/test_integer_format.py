import decimal
import fractions
import math
import random
import struct

import pytest

from experiments.serialization.integer_format import format_fixed, optimized
from experiments.serialization.integer_format.baseline import format_each
from experiments.serialization.integer_format.benchmark import SUITE


def same(values, places=6):
    values = list(values)
    values += [-value for value in values]
    texts = format_fixed(values, places)
    assert texts == format_each(values, places)
    return texts


@pytest.fixture
def formatted(monkeypatch):
    """The values that went to the formatter."""
    seen = []

    def watched(value, spec):
        seen.append(value)
        return format(value, spec)

    monkeypatch.setattr(optimized, "format", watched, raising=False)
    return seen


def test_known_texts():
    texts = ["1.500000", "-2.000000", "0.012346", "1234567.891000"]
    assert format_fixed([1.5, -2.0, 0.0123456, 1234567.891]) == texts
    assert format_fixed([1.115, 1.125, 1.135], 2) == ["1.11", "1.12", "1.14"]
    assert format_fixed([]) == []


def test_ordinary_values_do_not_need_the_formatter(formatted):
    pick = random.Random(1)
    same(pick.uniform(0.001, 1000) for _ in range(2000))
    assert len(formatted) < 40


def test_ties_are_left_to_the_formatter(formatted):
    # A multiple of 1/128 has seven decimals and ends with 5: exactly between two texts.
    ties = [odd / 128 for odd in range(1, 4001, 2)]
    texts = same(ties)
    assert set(map(abs, formatted)) == set(ties)
    assert {"0.007812", "0.023438"} <= set(texts)  # to even: once down, once up


def test_the_neighbours_of_ties():
    pick = random.Random(2)
    for places in (1, 2, 3, 6, 9):
        values = []
        for _ in range(400):
            near = (pick.randrange(10 ** pick.randint(1, 9)) + 0.5) / 10**places
            values += [near, math.nextafter(near, math.inf), math.nextafter(near, 0.0)]
        same(values, places)


def test_zero_keeps_its_sign():
    assert format_fixed([0.0, -0.0, -1e-9, 1e-9, -5e-324]) == [
        "0.000000",
        "-0.000000",
        "-0.000000",
        "0.000000",
        "-0.000000",
    ]


def test_the_border_of_the_proven_range(formatted):
    border = 2.0**43 / 1e6
    values = [border, math.nextafter(border, 0.0), math.nextafter(border, math.inf), border * 1.01]
    same(values)
    assert border * 1.01 in formatted
    formatted.clear()
    same([border * 0.99 - 0.25])
    assert formatted == []


@pytest.mark.parametrize("value", [1e16, 1.7976931348623157e308, 2.0**1000, math.inf, math.nan])
def test_large_and_special_values(value):
    same([value])


def test_any_bits_with_any_number_of_places():
    pick = random.Random(3)
    values = [struct.unpack("d", pick.randbytes(8))[0] for _ in range(300)]
    values += [pick.uniform(0, 1) * 10.0 ** pick.randint(-25, 20) for _ in range(500)]
    values += [float(pick.randrange(10**6)) for _ in range(50)]
    for places in range(1, 23):
        same(values, places)


def test_other_types_go_to_the_formatter(formatted):
    class Percent(float):
        def __format__(self, spec):
            return float.__format__(self * 100, spec) + "%"

    values = [7, True, decimal.Decimal("0.0000005"), Percent(0.5), 10**30]
    assert format_fixed(values) == format_each(values)
    assert len(formatted) == len(values)
    with pytest.raises(ValueError, match="format"):
        format_fixed(["text"])


def test_the_bound_in_the_proof():
    pick = random.Random(4)
    for _ in range(2000):
        places = pick.randint(1, 22)
        value = pick.uniform(0, 1) * 2.0**43 / 10.0**places
        exact = fractions.Fraction(value) * 10**places
        assert abs(exact - fractions.Fraction(value * 10.0**places)) < fractions.Fraction(1, 1024)
    assert all(int(10.0**places) == 10**places for places in range(1, 23))
    assert int(10.0**23) != 10**23


def test_wrong_numbers_of_places_are_refused():
    for places in (0, 23, -1):
        with pytest.raises(ValueError, match="places"):
            format_fixed([1.0], places)


def test_the_benchmark_compares_equal_texts():
    values = SUITE.datasets["small"]()
    expected, result = (variant.run(values) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result) and len(result) == 5000
