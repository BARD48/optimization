import json
import random
import sys

import pytest

from velopt.serialization.first_json_value import (
    JsonSearchError,
    TruncatedJson,
    baseline,
    first_json_value,
    optimized,
)

VALUE = {
    "text": 'a } ] { [ " \\ \n é 😀 \x00',
    "list": [1, -2.5e-7, 0, [], {}, [[{}]]],
    "words": [True, False, None, float("inf"), -float("inf")],
    "{": {"}": "]"},
    "last": 12.5,
}


@pytest.mark.parametrize("options", [{}, {"ensure_ascii": False}, {"indent": 2}], ids=str)
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("", ""),
        ("Here you are:\n```json\n", "\n```\nMore {text} [here]"),
        ("Use {name}, [x], { a: 1 }, [see below], {'a': 1}, ]}: ", " and [1, 2] {}"),
        ('He said "', '" and left'),
        ("a { b [ c ", ""),
    ],
)
def test_the_value_is_found_whatever_stands_around_it(options, before, after):
    for value in (VALUE, [VALUE, 1], {}, [], [[]], [""]):
        text = before + json.dumps(value, **options) + after
        assert first_json_value(text) == value
        assert first_json_value(text, unique_names=True) == value


def test_random_values_in_random_prose():
    pick = random.Random(3)
    prose = ["word ", "{", "[", "}", "]", '"', "\\", "{x} ", "[y] ", ",", ":", "\n", "```", "true "]

    def value(depth=0):
        kind = pick.randrange(6 if depth < 3 else 4)
        if kind < 4:
            return pick.choice(["", "}", '"', "\\", 1, 2.5, True, None])
        if kind == 4:
            return [value(depth + 1) for _ in range(pick.randrange(4))]
        return {pick.choice("ab{}[]\\"): value(depth + 1) for _ in range(pick.randrange(4))}

    checked = 0
    for _ in range(1500):
        text = "".join(pick.choices(prose, k=pick.randrange(6)))
        text += json.dumps([value()]) + "".join(pick.choices(prose, k=pick.randrange(4)))
        try:
            found = first_json_value(text)
        except TruncatedJson:
            continue  # the prose ended in something that could be the start of a value
        assert found == baseline.first_json_value(text)
        checked += 1
    assert checked > 1000


@pytest.mark.parametrize("options", [{}, {"ensure_ascii": False}, {"indent": 1}], ids=str)
def test_a_value_cut_anywhere_is_truncated(options):
    body = json.dumps(VALUE, **options)
    for end in range(1, len(body)):
        with pytest.raises(TruncatedJson):
            first_json_value("Look: " + body[:end])


@pytest.mark.parametrize(
    "end",
    ["", " ", "1", "1 ", "1,", "[1],", "-", "1.", "1.5", "1e", "1E", "1e+", "1e-1", "t", "tru",
     "true", "fals", "n", "N", "Na", "I", "Infinit", "-I", '"', '"a', '"\\', '"\\u', '"\\u0',
     '"\\u12f', '"\\u12fa', '"\\ud83d\\u1', '"\\\\u12', "[", "[1, ", "{", '{"a', '{"a"', '{"a":',
     '{"a":1,'],
)  # fmt: skip
def test_every_way_to_end_too_early(end):
    with pytest.raises(TruncatedJson):
        first_json_value('x {"a": [0, ' + end)


@pytest.mark.parametrize(
    "bad",
    [
        "1x",
        "tru]",
        "nul,",
        "'a'",
        '"\\x',
        '"\\u12g4"',
        '"a\nb"',
        "1 2",
        ",",
        '{"a" 1',
        "01",
        '"a"e',
    ],
)
def test_a_bracket_that_opens_no_value_is_passed_over(bad):
    assert first_json_value("[" + bad + ' then {"b": 2} end') == {"b": 2}


def test_a_complete_piece_of_a_truncated_value_is_not_the_answer():
    text = '{"ids": [1, 2], "name": "x'
    assert baseline.first_json_value(text) == [1, 2]
    with pytest.raises(TruncatedJson):
        first_json_value(text)


@pytest.mark.parametrize("text", ["", "no brackets", "{name} [x] }{x ][,", "a ] b } c", "[a", "{a"])
def test_no_value(text):
    with pytest.raises(JsonSearchError) as caught:
        first_json_value(text)
    assert not isinstance(caught.value, TruncatedJson)


def test_a_bracket_at_the_end_may_be_the_start_of_a_value():
    for text in ("see [", "see { \n", '"[1'):
        with pytest.raises(TruncatedJson):
            first_json_value(text)


def test_repeated_names():
    text = 'x {"a": {"b": 1, "\\u0062": 2}} [3]'
    assert first_json_value(text) == {"a": {"b": 2}}
    with pytest.raises(JsonSearchError, match="repeated"):
        first_json_value(text, unique_names=True)


def test_values_python_refuses():
    with pytest.raises(JsonSearchError, match="deeply"):
        first_json_value("x " + "[" * 200_000 + "]" * 200_000)
    digits = sys.get_int_max_str_digits() + 1
    with pytest.raises(JsonSearchError, match="digits"):
        first_json_value("[" + "1" * digits + "]")


def test_a_value_far_behind_many_brackets(monkeypatch):
    places = []

    class Recorded(json.JSONDecoder):
        def raw_decode(self, text, idx=0):
            places.append(idx)
            return super().raw_decode(text, idx)

    monkeypatch.setattr(optimized.json, "JSONDecoder", Recorded)
    text = "[0x {" * 9000 + '{"a": ["found"]} [x'
    assert first_json_value(text) == {"a": ["found"]}
    assert len(places) == 9001
    # What an error costs grows with its distance from the start, so the start must keep up.
    assert max(places) <= optimized._FAR
