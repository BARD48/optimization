import math
import random
import struct
import sys
from array import array
from decimal import Decimal

import pytest

from velopt.native.fixed_decimals import baseline, format_fixed, optimized


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def finite_doubles(count, seed):
    """Random bit patterns: every exponent is as likely as any other."""
    pick = random.Random(seed)
    found = []
    while len(found) < count:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            found.append(value)
    return found


@pytest.mark.parametrize("decimals", range(18))
def test_the_text_is_pythons_text(decimals):
    pick = random.Random(decimals)
    values = finite_doubles(200, decimals)
    values += [pick.uniform(-2, 2) for _ in range(300)]
    values += [pick.uniform(-1, 1) * 10.0 ** pick.randrange(-18, 25) for _ in range(300)]
    # Odd numbers of halves of the last digit: exact ties, which go to the even digit.
    values += [(2 * pick.randrange(10**7) - 9999999) / 2 ** (decimals + 1) for _ in range(300)]
    expected = [f"{value:.{decimals}f}" for value in values]
    assert format_fixed(array("d", values), decimals, " ").split(" ") == expected


def test_ties_and_their_neighbours():
    for decimals in range(8):
        for units in (0, 1, 2, 3, 9, 10, 99999):
            tie = (2 * units + 1) / 2 ** (decimals + 1)
            for value in (tie, math.nextafter(tie, 0), math.nextafter(tie, math.inf)):
                exact = Decimal(value).quantize(Decimal(1).scaleb(-decimals))  # half to even
                assert format_fixed([value, -value], decimals) == f"{exact:f},-{exact:f}"


def test_the_ends_of_the_range():
    largest, smallest = sys.float_info.max, math.ulp(0.0)
    values = [0.0, -0.0, largest, -largest, smallest, -smallest, sys.float_info.min]
    values += [2.0**n + d for n in (52, 53, 63, 64, 65, 87, 128) for d in (-1, 0, 1)]
    values += [-1e-9, 0.9999995, 0.99999949999, 999999.9999995]
    for decimals in (0, 1, 6, 17):
        expected = ",".join(f"{value:.{decimals}f}" for value in values)
        assert format_fixed(values, decimals) == expected


def test_any_iterable_of_numbers_and_any_separator():
    expected = "1.0%d2.0%d3.5"
    for values in ([1, 2, 3.5], (1, 2, 3.5), iter([1, 2, 3.5]), array("f", [1, 2, 3.5])):
        assert format_fixed(values, 1, "%d") == expected
    assert format_fixed([1, 2], 0, "") == "12"
    assert format_fixed([1, 2], 0, " \u00e7\0") == "1 \u00e7\x002"
    assert format_fixed([1, 2], 0, "\ud800") == "1\ud8002"
    assert format_fixed([]) == format_fixed(array("d")) == ""
    assert format_fixed([True, Decimal("0.5")], 1) == "1.0,0.5"


@pytest.mark.parametrize("wrong", [math.nan, math.inf, -math.inf])
def test_what_has_no_decimals_is_refused(wrong):
    for function in (format_fixed, baseline.format_fixed):
        with pytest.raises(ValueError, match=r"values\[1\]"):
            function([1.0, wrong, wrong])


def test_wrong_arguments():
    for decimals in (-1, 18, 2.0, True, None):
        with pytest.raises(ValueError, match="decimals"):
            format_fixed([1.0], decimals)
    with pytest.raises(TypeError, match="separator"):
        format_fixed([1.0], 1, b",")
    for values in (["1"], [None], 5):
        with pytest.raises(TypeError):
            format_fixed(values)
    with pytest.raises(OverflowError):
        format_fixed([10**400])


def test_the_array_is_free_again_afterwards():
    values = array("d", [1, 2])
    format_fixed(values)
    values.append(math.nan)
    with pytest.raises(ValueError):
        format_fixed(values)
    values.pop()  # raises BufferError while the buffer is held


def test_the_extension_answers_by_itself(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    monkeypatch.setattr(optimized, "_in_python", None)
    assert format_fixed([0.125, -1e300], 2).startswith("0.12,-1000000000000000052504760255204420")
