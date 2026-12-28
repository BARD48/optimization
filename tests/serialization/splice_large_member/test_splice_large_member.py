import json
import math
import random
import struct
import sys
from array import array

import pytest

from velopt.serialization.splice_large_member import baseline, loads_spliced, optimized


@pytest.fixture(params=[1, 7, 1 << 16])
def slices(request, monkeypatch):
    monkeypatch.setattr(optimized, "_SLICE", request.param)


def outcome(read, data):
    try:
        return "value", read(data)
    except (ValueError, RecursionError) as error:
        return type(error).__name__, str(error)


def same(data, name="x"):
    """Equal to json.loads, member by member, with an array counted as the list it stands for."""
    kind, usual = outcome(json.loads, data)
    result_kind, result = outcome(lambda d: loads_spliced(d, name), data)
    assert result_kind == kind
    if kind == "value" and isinstance(usual, dict) and isinstance(result.get(name), array):
        assert list(result) == list(usual)
        result = {**result, name: result[name].tolist()}
    assert repr(result) == repr(usual) or result == usual
    return kind


def test_random_documents(slices):
    pick = random.Random(4)
    packed = 0
    for _ in range(300):
        numbers = [
            pick.choice([pick.gauss(0, 1), pick.randint(-9, 9), 1e300, -0.0]) for _ in range(9)
        ]
        members = {"a": "x: [1]", "b": {"x": [1]}, "x": numbers[: pick.randrange(10)], "é": [1, 2]}
        names = pick.sample(list(members), 4)
        chosen = {n: members[n] for n in names}
        text = json.dumps(chosen, indent=pick.choice((None, 1)), ensure_ascii=False)
        for data in (text, text.encode()):
            assert same(data) == "value"
            packed += isinstance(loads_spliced(data, "x")["x"], array)
    assert packed == 600


def test_the_numbers_have_the_same_bits(slices):
    pick, values = random.Random(5), []
    while len(values) < 300:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            values.append(value)
    result = loads_spliced(json.dumps({"x": values}), "x")["x"]
    assert result.tobytes() == array("d", values).tobytes()


@pytest.mark.parametrize(
    "value",
    ['[1, "2"]', '["a]b", 1]', "[[1]]", "[1, [2], 3]", "[null]", "[true, 1]", "[{}]", "{}", "1",
     '"[1]"', "null", "[9007199254740993]", "[1" + "0" * 400 + "]"],
)  # fmt: skip
def test_other_values_stay_what_json_makes_of_them(value, slices):
    for text in (f'{{"x": {value}}}', f'{{"y": 1, "x": {value}, "z": 2}}'):
        assert same(text) == "value"
        assert not isinstance(loads_spliced(text, "x")["x"], array)


def test_integers_that_are_exact_become_floats(slices):
    result = loads_spliced('{"x": [1, -2, 9007199254740992, 1e2, 1000000000000000000000]}', "x")
    assert result["x"] == array("d", [1, -2, 2**53, 100, 10**21])
    assert baseline.loads_spliced('{"x": [1, 2.5]}', "x") == {"x": array("d", [1, 2.5])}


@pytest.mark.parametrize(
    "array_text",
    ["[,]", "[1,]", "[,1]", "[1,,2]", "[1 2]", "[1", "[1, 2", "[01]", "[1.]", "[+1]", "[1_0]",
     "[nan]", "[1;2]", "[ , ]", "[1, ,2]", "[1,2,]", "[.5]", "[0x1]", "[1]]"],
)  # fmt: skip
def test_damaged_arrays_are_refused_as_json_does(array_text, slices):
    for text in (f'{{"x": {array_text}}}', f'{{"x": {array_text}, "y": [1]}}'):
        assert same(text) == "JSONDecodeError"


def test_empty_arrays_and_space(slices):
    for text in ('{"x": []}', '{"x": [ \n ]}', ' {"x" : [ 1 , 2\n,3 ] } '):
        assert same(text) == "value" and isinstance(loads_spliced(text, "x")["x"], array)


def test_special_numbers(slices):
    result = loads_spliced('{"x": [NaN, Infinity, -Infinity, 1e999, -0, -0.0]}', "x")["x"]
    assert isinstance(result, array) and math.isnan(result[0])
    assert result[1:].tobytes() == array("d", [math.inf, -math.inf, math.inf, 0.0, -0.0]).tobytes()


def test_names():
    assert loads_spliced('{"x": [1], "x": [2, 3]}', "x") == {"x": array("d", [2, 3])}
    assert loads_spliced('{"x": [1], "x": null}', "x") == {"x": None}
    assert loads_spliced('{"\\u0078": [1]}', "x") == {"x": [1]}
    assert loads_spliced('{"y": [1]}', "x") == {"y": [1]}
    for text in ("{}", "[1]", "3", '{"y": {"x": [1]}}'):
        assert loads_spliced(text, "x") == json.loads(text)


def test_every_truncation_and_random_damage(monkeypatch):
    monkeypatch.setattr(optimized, "_SLICE", 5)
    good = b' {"a": "]", "x": [1.5, -2, 3e1, 4], "b": {"x": [1]}} '
    for end in range(len(good) - 2):
        assert same(good[:end]) == "JSONDecodeError"
    pick, seen = random.Random(6), set()
    for _ in range(2500):
        damaged = bytearray(good)
        damaged[pick.randrange(len(good))] = pick.choice(b'{}[],:"\\0e.- \xff')
        seen.add(same(bytes(damaged)))
    assert {"value", "JSONDecodeError", "UnicodeDecodeError"} <= seen


def test_other_encodings_many_members_and_long_integers():
    text = '{"x": [1.5, 2]}'
    for encoding in ("utf-8-sig", "utf-16", "utf-32-le"):
        assert loads_spliced(text.encode(encoding), "x") == {"x": [1.5, 2]}
    many = json.dumps({**{str(n): n for n in range(1000)}, "x": [1.5]})
    assert loads_spliced(many, "x") == json.loads(many)
    assert same('{"x": [' + "9" * (sys.get_int_max_str_digits() + 1) + "]}") == "ValueError"
    with pytest.raises(TypeError):
        loads_spliced(None, "x")


def test_the_array_is_read_in_slices(monkeypatch):
    lengths, loads = [], json.loads
    fake = type("Json", (), {"loads": staticmethod(lambda t: lengths.append(len(t)) or loads(t))})
    text = json.dumps({"x": [n / 3 for n in range(20_000)]})
    monkeypatch.setattr(optimized, "json", fake)
    assert len(loads_spliced(text, "x")["x"]) == 20_000
    assert len(lengths) > 3 and max(lengths) < optimized._SLICE + 40
