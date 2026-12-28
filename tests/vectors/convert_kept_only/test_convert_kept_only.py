import json
import math
import random
import struct
import sys

import pytest

from velopt.vectors.convert_kept_only import baseline, optimized, parse_prefix


def outcome(parse, text, dims):
    try:
        return struct.pack(f"<{dims}d", *parse(text, dims))
    except ValueError:
        return ValueError


def same(text, dims):
    expected = outcome(baseline.parse_prefix, text, dims)
    assert outcome(parse_prefix, text, dims) == expected
    return expected


def test_the_kept_floats_have_the_same_bits():
    pick, values = random.Random(1), [0.0, -0.0, 5e-324, 1.7976931348623157e308, 0.1]
    while len(values) < 2000:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            values.append(value)
    text = json.dumps(values)
    for dims in (1, 5, 700, 2000):
        assert same(text, dims) == struct.pack(f"<{dims}d", *values[:dims])
        assert same(text.encode(), dims) == struct.pack(f"<{dims}d", *values[:dims])


def test_integers_and_other_spellings():
    text = " [ 1, -0, 0, -7, 1E2, 1e-2, 0.10, -0.0, 9007199254740993, 1.5e+3 ] \n"
    for dims in range(1, 11):
        assert same(text, dims) is not ValueError
    assert all(type(value) is float for value in parse_prefix(text, 10))


@pytest.mark.parametrize(
    "bad",
    ["1.", ".5", "01.5", "1.5.5", "+1.5", "1.5e", "1_0.5", "0x1", "1,5,", "--1", '"1.5"', "null",
     "true", "[1.5]", "{}", "NaN", "Infinity", "-Infinity", "", "1.5 1.5", "nan"],
)  # fmt: skip
def test_malformed_components_are_refused_wherever_they_stand(bad):
    for text in (f"[{bad}, 0.5, 0.5]", f"[0.5, {bad}, 0.5]", f"[0.5, 0.5, {bad}]"):
        assert same(text, 1) is ValueError
        assert same(text, 3) is ValueError


@pytest.mark.parametrize(
    "text", ["", "[", "[1.5", "1.5", "{}", '"[1.5]"', "null", "[1.5]]", "[1.5] x"]
)
def test_other_documents(text):
    assert same(text, 1) is ValueError


@pytest.mark.parametrize("number", ["1e999", "-1e999", "1" + "0" * 400])
def test_numbers_too_large_for_a_float(number):
    assert same(f"[0.5, {number}]", 2) is ValueError
    assert same(f"[0.5, {number}]", 1) == struct.pack("<d", 0.5)


def test_too_few_components_and_wrong_dims():
    assert same("[1.5, 2.5]", 3) is ValueError
    assert same("[]", 1) is ValueError
    for dims in (0, -1, True, 1.0, None):
        with pytest.raises(ValueError, match="dims"):
            parse_prefix("[1.5]", dims)


def test_the_digit_limit_and_bad_bytes():
    limit = sys.get_int_max_str_digits()
    assert same("[0.5, " + "9" * (limit + 1) + "]", 1) is ValueError
    assert same("[0.5, " + "9" * limit + "]", 1) is not ValueError
    with pytest.raises(UnicodeDecodeError):
        parse_prefix(b"[1.5, \xff]", 1)


def test_only_the_kept_components_are_converted(monkeypatch):
    converted = []

    def counted(value):
        converted.append(value)
        return float(value)

    monkeypatch.setattr(optimized, "float", counted, raising=False)
    assert parse_prefix("[1.5, 2.5, 3.5, 4.5]", 2) == [1.5, 2.5]
    assert converted == [b"1.5", b"2.5"]
