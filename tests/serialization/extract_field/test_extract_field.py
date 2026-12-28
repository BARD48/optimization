import json
import math
import random
import sys

import pytest

from velopt.bench.data import vector_answer
from velopt.serialization.extract_field import FieldError, baseline, extract_field, optimized

#: Long enough to leave the short cut for small documents, whatever stands around it.
BULK = '"bulk": [' + ", ".join(f"{n / 7!r}" for n in range(200)) + "]"


def outcome(read, *arguments):
    """What a call gives, or the type and text of its error."""
    try:
        return "value", repr(read(*arguments))
    except (ValueError, RecursionError) as error:
        return type(error).__name__, str(error)


def same_as_usual(document, name="usage"):
    expected = outcome(baseline.extract_field, document, name)
    assert outcome(extract_field, document, name) == expected
    return expected


@pytest.mark.parametrize(
    "member",
    [
        '"usage": {"units": 7, "share": 0.25}',
        '"usage": [1, 2.5, -0.0, -0, 1e400, NaN, -Infinity]',
        '"usage": null',
        '"usage": "text"',
        '"\\u0075sage": 1',
        '"usage": 1, "usage": 2',
        '"usage": 1, "\\u0075sage": 2',
        '"\\u0075sage": 1, "usage": 2',
        '"inner": {"usage": 1}',
        '"inner": {"usage": 1}, "usage": 2, "again": [{"usage": 3}]',
        '"text": "\\"usage\\": 9, ", "usage": 1',
        '"text": "usage", "usage ": 5',
        '"text": "\\\\", "usage": 1',
        '"other": 1',
    ],
)
def test_the_member_is_the_one_json_would_find(member):
    for document in (
        "{" + member + "}",
        "{" + member + ", " + BULK + "}",
        "{" + BULK + ", " + member + "}",
        " \n{\t" + BULK + "\r,\n" + member + " } \t",
    ):
        same_as_usual(document)
        same_as_usual(document.encode())
        same_as_usual(bytearray(document.encode()))


@pytest.mark.parametrize(
    "document", ["[1]", "3", '"usage"', "null", "true", "[" + "1.5," * 900 + "1]"]
)
def test_a_document_that_is_no_object_is_refused_even_with_a_default(document):
    assert json.loads(document) is None or json.loads(document)
    for default in ((), (None,)):
        with pytest.raises(FieldError, match="not an object"):
            extract_field(document, "usage", *default)


def test_a_missing_member():
    for document in ("{}", "{" + BULK + "}"):
        with pytest.raises(FieldError, match="no member 'usage'"):
            extract_field(document, "usage")
        assert extract_field(document, "usage", None) is None
        assert extract_field(document, "usage", 5) == 5


@pytest.mark.parametrize("short", [True, False])
def test_damage_anywhere_is_an_error_and_a_default_does_not_hide_it(short):
    body = b'{"usage": {"n": 1}, "list": [1.5, "a", {"b": null}]' + (
        b"}" if short else b", " + BULK.encode() + b"}"
    )
    assert extract_field(body, "usage") == {"n": 1}
    for end in {*range(0, len(body), 1 if short else 7), *range(len(body) - 40, len(body))}:
        with pytest.raises(ValueError) as caught:
            extract_field(body[:end], "usage", None)
        assert not isinstance(caught.value, FieldError)
        assert same_as_usual(body[:end])[0] == "JSONDecodeError"


@pytest.mark.parametrize(
    "tail", [" x", "}", ",", "{}", "\x00", "\x0b", "\ufeff", " 1", "\u00a0", '"usage": 3}']
)
def test_text_after_the_document_is_an_error(tail):
    assert same_as_usual("{" + BULK + ', "usage": 1}' + tail)[0] == "JSONDecodeError"


@pytest.mark.parametrize(
    "piece",
    ["01", "1.", ".5", "+1", "1e", "0x1", "nan", "1_0", "tru", "[1,]", "[1 2]", "{1: 2}", "'a'",
     '{"a" 1}', '{"a": 1,}', '"\t"', '"\\x"', '"\\u12"', "[", "]", "", "/**/1", "--1", "1.e5"],
)  # fmt: skip
def test_bad_values_in_members_nobody_asked_for(piece):
    for document in (
        "{" + BULK + ', "other": ' + piece + ', "usage": 1}',
        "{" + BULK + ', "usage": 1, "other": [2, ' + piece + "]}",
    ):
        assert same_as_usual(document)[0] == "JSONDecodeError"


def test_random_damage_is_judged_as_json_does():
    pick = random.Random(4)
    good = (
        "{" + BULK + ', "usage": {"n": [1, 2.5]}, "note": "a\\nb \\u00e9 é", "z": true}'
    ).encode()
    seen = set()
    for _ in range(1500):
        damaged = bytearray(good)
        at = pick.randrange(len(damaged))
        change = pick.choice(("drop", "swap", "insert"))
        if change == "drop":
            del damaged[at]
        elif change == "swap":
            damaged[at] = pick.choice(b'{}[],:"\\0e.- \xff')
        else:
            damaged.insert(at, pick.choice(b'{}[],:"\\0e.- \xff'))
        seen.add(same_as_usual(bytes(damaged))[0])
    assert {"value", "JSONDecodeError", "UnicodeDecodeError"} <= seen


@pytest.mark.parametrize(
    "bad", [b"\xff", b"\xc3", b"\xed\xa0\x80", b"\xc0\x80", b"\xf4\x90\x80\x80"]
)
def test_bytes_that_are_not_utf_8(bad):
    for head in (b"{", b"{" + BULK.encode() + b", "):
        with pytest.raises(UnicodeDecodeError):
            extract_field(head + b'"usage": 1, "x": "' + bad + b'"}', "usage")


def test_a_byte_order_mark_and_other_encodings_are_refused():
    for body in ('{"usage": 1}', "{" + BULK + ', "usage": 1}'):
        for document in ("\ufeff" + body, body.encode("utf-8-sig")):
            with pytest.raises(json.JSONDecodeError, match="BOM"):
                extract_field(document, "usage")
        for encoding in ("utf-16", "utf-16-le", "utf-32"):
            with pytest.raises(ValueError):
                extract_field(body.encode(encoding), "usage")


@pytest.mark.parametrize("before", [0, 1, 17, 4299, 4300, 4301, 9000])
def test_integers_around_the_digit_limit(before):
    limit = sys.get_int_max_str_digits()
    head = '{"pad": "' + "x" * before + '", ' + BULK + ', "usage": 1, "other": '
    for digits, kind in ((limit - 1, "value"), (limit, "value"), (limit + 1, "ValueError")):
        number = "7" * digits
        assert same_as_usual(head + number + "}")[0] == kind
        assert same_as_usual(head + "-" + number + "}")[0] == kind
        assert same_as_usual(head + number + ".5}")[0] == "value"
        assert same_as_usual(head + "0." + number + "}")[0] == "value"
        assert same_as_usual(head + '"' + number + '"}')[0] == "value"
        assert same_as_usual('{"usage": ' + number + ", " + BULK + "}")[0] == kind


def test_the_digit_limit_can_be_switched_off():
    limit = sys.get_int_max_str_digits()
    document = "{" + BULK + ', "usage": 1, "other": ' + "7" * (limit + 1) + "}"
    try:
        sys.set_int_max_str_digits(0)
        assert extract_field(document, "usage") == 1
    finally:
        sys.set_int_max_str_digits(limit)


@pytest.mark.parametrize("place", ["usage", "other"])
def test_nesting_too_deep_for_json(place):
    depth = 200_000
    document = "{" + BULK + f', "{place}": ' + "[" * depth + "]" * depth + "}"
    for read in (baseline.extract_field, extract_field):
        with pytest.raises(RecursionError):
            read(document, "usage", None)


def test_objects_with_many_members_go_to_the_ordinary_parser(monkeypatch):
    many = json.dumps({f"name {n}": n / 3 for n in range(500)})
    for name in ("name 0", "name 17", "name 499", "name 500"):
        same_as_usual(many, name)
    steps = []
    after = optimized._AFTER
    fake = type("Counted", (), {"match": lambda self, *a: steps.append(1) or after.match(*a)})()
    monkeypatch.setattr(optimized, "_AFTER", fake)
    assert extract_field(many, "name 499") == 499 / 3
    assert len(steps) == optimized._FEW


def test_skipped_numbers_are_not_converted(monkeypatch):
    def no_full_parse(text):
        raise AssertionError("the whole document was decoded")

    answer = vector_answer(8, 200)
    monkeypatch.setattr(optimized.json, "loads", no_full_parse)
    assert extract_field(answer, "usage") == {"units": 56}


def test_special_values_keep_their_types():
    document = "{" + BULK + ', "usage": [1, 1.0, -0.0, true, null, 1e999, NaN]}'
    whole, real, zero, true, none, huge, nan = extract_field(document, "usage")
    assert type(whole) is int and type(real) is float
    assert math.copysign(1, zero) == -1 and true is True and none is None
    assert huge == math.inf and math.isnan(nan)


def test_wrong_arguments():
    with pytest.raises(TypeError):
        extract_field("{}", b"usage")
    for data in (None, 5, ["{}"]):
        with pytest.raises(TypeError):
            extract_field(data, "usage")
