import json
import math
import random
import sys

import pytest

from velopt.serialization.skip_numbers import baseline, loads_without_numbers
from velopt.serialization.skip_numbers.benchmark import without_numbers


def random_value(pick, depth=0):
    kind = pick.randrange(9 if depth < 4 else 6)
    if kind == 0:
        return pick.choice(["", "a", '"', "\\", "é", "1.5", "\U0001f600", "\n", "null", "[1]"])
    if kind == 1:
        return pick.randint(-(10**20), 10**20)
    if kind == 2:
        return pick.uniform(-1, 1) * 10 ** pick.randint(-300, 300)
    if kind < 6:
        return (True, False, None)[kind - 3]
    if kind == 6:
        return {str(pick.randrange(20)): random_value(pick, depth + 1) for _ in range(4)}
    return [random_value(pick, depth + 1) for _ in range(pick.randrange(5))]


def outcome(read, data):
    try:
        return "value", read(data)
    except (ValueError, RecursionError) as error:
        return type(error).__name__, str(error)


def same_verdict(data):
    kind, usual = outcome(baseline.loads_without_numbers, data)
    result_kind, result = outcome(loads_without_numbers, data)
    assert result_kind == kind
    assert result == (without_numbers(usual) if kind == "value" else usual)
    return kind


def test_random_documents_keep_structure_and_strings():
    pick = random.Random(1)
    for _ in range(400):
        value = random_value(pick)
        text = json.dumps(value, ensure_ascii=pick.random() < 0.5, indent=pick.choice((None, 1)))
        assert loads_without_numbers(text) == without_numbers(value)
        assert same_verdict(text.encode()) == "value"
        assert same_verdict(bytearray(text.encode("utf-16"))) == "value"


@pytest.mark.parametrize("number", ["0", "-0", "7", "-1.5", "1e5", "1E-5", "0.0", "1e999"])
def test_a_number_is_a_placeholder_wherever_it_stands(number):
    assert loads_without_numbers(number) is None
    assert loads_without_numbers(f'{{"a": [{number}, "{number}"]}}') == {"a": [None, number]}


def test_other_values_are_untouched():
    result = loads_without_numbers('[true, false, null, "", {}, [], NaN, -Infinity]')
    assert result[:6] == [True, False, None, "", {}, []]
    assert math.isnan(result[6]) and result[7] == -math.inf
    assert loads_without_numbers('{"a": 1, "a": "x"}') == {"a": "x"}


@pytest.mark.parametrize(
    "text",
    ["", "01", "1.", ".5", "+1", "1e", "-", "1_0", "0x1", "[1,]", "[1", '{"a":1', "1 2", "nan",
     '{"a" 1}', '"a', "tru", "\ufeff1"],
)  # fmt: skip
def test_what_json_refuses_is_refused_in_the_same_words(text):
    assert same_verdict(text) == "JSONDecodeError"


def test_random_damage_is_judged_as_json_does():
    pick = random.Random(5)
    good = b'{"a": [1, -2.5e3, "x\\n\\u00e9"], "b": {"c": null, "d": true}, "e": 0}'
    seen = set()
    for _ in range(2000):
        damaged = bytearray(good)
        damaged[pick.randrange(len(good))] = pick.choice(b'{}[],:"\\0e.- \xff')
        seen.add(same_verdict(bytes(damaged)))
    assert {"value", "JSONDecodeError", "UnicodeDecodeError"} <= seen


@pytest.mark.parametrize("before", [0, 1, 4298, 4301, 8611])
@pytest.mark.parametrize("encoding", [None, "utf-8", "utf-8-sig", "utf-16", "utf-16-be", "utf-32"])
def test_integers_around_the_digit_limit(before, encoding):
    limit = sys.get_int_max_str_digits()
    for digits, sign, tail, kind in (
        (limit, "", "", "value"),
        (limit, "-", "", "value"),
        (limit + 1, "", "", "ValueError"),
        (limit + 1, "-", "", "ValueError"),
        (limit + 1, "", ".5", "value"),
        (limit + 1, "", "e1", "value"),
    ):
        text = '["' + "x" * before + '", ' + sign + "8" * digits + tail + "]"
        assert same_verdict(text.encode(encoding) if encoding else text) == kind
    text = '["' + "x" * before + "8" * (limit + 1) + '"]'
    assert same_verdict(text.encode(encoding) if encoding else text) == "value"


def test_very_deep_nesting():
    with pytest.raises(RecursionError):
        loads_without_numbers("[" * 200_000 + "]" * 200_000)


def test_wrong_types():
    for data in (None, 5, ["1"], memoryview(b"1")):
        with pytest.raises(TypeError):
            loads_without_numbers(data)
