import json
import random
import sys

import pytest

from velopt.native.selective_json import FieldError, extract_field, native_available, optimized

HARD = [
    '{"usage": 1}',
    ' {"a": {"usage": 2}, "usage": 3, "b": [{"usage": 4}]} ',
    '{"usage": 1, "\\u0075sage": 2}',
    '{"\\u0075sage": 1, "usage": 2}',
    '{"a": "\\"usage\\": 5", "usage": "\\"}"}',
    '{"usage": {"deep": [1, 2.50, -0, -0.0, 1e400, NaN, -Infinity, "\\ud83d\\ude00"]}}',
    '{"usage": "\\ud800"}',
    '{"\\ud800": 1, "usage": 2}',
    '{"us\\u0061ge\\ud800": 1, "usage": 2}',
    '{"": 0, "usage": ""}',
    '{"usage": "\x7f \u00e9 \U0001f600"}',
    "{}",
    '{"usag": 1, "usage ": 2, "Usage": 3}',
    "[1, 2]",
    '"usage"',
    "null",
    "",
    "  ",
    '\ufeff{"usage": 1}',
    '{"usage": 1} {}',
    '{"usage": 1}\x00',
    '{"usage": 1,}',
    '{"usage": 01}',
    '{"usage": 1.}',
    '{"usage": "a\nb"}',
    "{'usage': 1}",
    '{"usage": tru}',
    '{"usage": 1 "a": 2}',
    '{"a": +1, "usage": 1}',
    '{"usage"}',
]


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif not native_available():
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def outcome(call):
    """The value as text, which tells 1 from 1.0 and shows NaN, or the error's type and message."""
    try:
        return "value", repr(call())
    except (ValueError, RecursionError, KeyError) as error:
        return type(error), str(error)


def expected(data, name="usage"):
    def call():
        document = json.loads(data if isinstance(data, str) else str(data, "utf-8"))
        if not isinstance(document, dict):
            raise FieldError(f"the document is {type(document).__name__}, not an object")
        if name not in document:
            raise FieldError(f"the document has no member {name!r}")
        return document[name]

    return outcome(call)


def same(data, name="usage"):
    return outcome(lambda: extract_field(data, name)) == expected(data, name)


@pytest.mark.parametrize("text", HARD)
def test_hard_documents_give_what_json_gives(text):
    assert same(text)
    raw = text.encode()
    assert same(raw) and same(bytearray(raw))
    assert same(raw, "a") and same(raw, "") and same(raw, "\ud800")


def test_every_prefix_deletion_and_changed_byte():
    raw = '{"n": [1, -2.5e3, "\\u00e9ü"], "usage": {"u": 14}, "x": null}'.encode()
    assert same(raw)
    for at in range(len(raw)):
        assert same(raw[:at]), raw[:at]
        assert same(raw[:at] + raw[at + 1 :]), at
        for byte in range(256):
            changed = raw[:at] + bytes((byte,)) + raw[at + 1 :]
            assert same(changed), changed


def generated(pick, depth):
    kind = pick.randrange(9 if depth else 7)
    if kind == 7:
        return [generated(pick, depth - 1) for _ in range(pick.randrange(4))]
    if kind == 8:
        names = pick.sample(["usage", "a", "b\\", '"', "é", ""], pick.randrange(5))
        return {name: generated(pick, depth - 1) for name in names}
    text = "".join(pick.choices('ab"\\\n\t{}[]:,é\u2028😀', k=pick.randrange(12)))
    return [None, True, pick.randrange(-(10**20), 10**20), pick.random(), 1e-300, text, ""][kind]


def test_generated_documents():
    pick = random.Random(7)
    for _ in range(300):
        names = pick.choices(["usage", "a", "usage ", "é"], k=pick.randrange(6))
        members = [
            json.dumps(name)
            + pick.choice([":", " : "])
            + json.dumps(
                generated(pick, 4),
                ensure_ascii=pick.random() < 0.5,
                indent=pick.choice([None, 1]),
            )
            for name in names
        ]
        text = "{" + pick.choice([",", " , ", "\r\n,\t"]).join(members) + "}"
        assert same(text) and same(text.encode()), text


def test_default_is_for_a_missing_member_only():
    assert extract_field(b'{"a": 1}', "b", None) is None
    assert extract_field(b'{"a": null}', "a", 5) is None
    with pytest.raises(FieldError, match="not an object"):
        extract_field(b"[]", "a", 5)
    with pytest.raises(json.JSONDecodeError):
        extract_field(b'{"a": 1', "b", 5)


@pytest.mark.parametrize("digits", [639, 640, 641, 4300, 4301])
def test_long_integers_follow_the_interpreters_limit(digits):
    number = "9" * digits
    assert same(f'{{"usage": 1, "a": {number}}}')
    assert same(f'{{"usage": -{number}}}')
    assert same(f'{{"usage": {number}.5}}')


@pytest.mark.parametrize("depth", [1, 198, 199, 200, 201, 300])
def test_deep_nesting(depth):
    assert same('{"usage": ' + "[" * depth + "]" * depth + "}")
    assert same('{"a": ' + '{"a": ' * depth + "1" + "}" * depth + ', "usage": 2}')


def test_nesting_beyond_the_parser_is_its_error():
    text = '{"usage": ' + "[" * 200_000
    kind, _ = outcome(lambda: extract_field(text, "usage"))
    assert kind in (RecursionError, json.JSONDecodeError) and kind is expected(text)[0]


def test_other_encodings_are_refused_as_strict_utf8_refuses_them():
    text = '{"usage": "é"}'
    for encoding in ("utf-16", "utf-16-le", "utf-32", "utf-8-sig", "latin-1"):
        assert same(text.encode(encoding)), encoding
    assert same(b'{"usage": "\xed\xa0\x80"}')


def test_wrong_types():
    for name in (None, 1, b"usage"):
        with pytest.raises(TypeError, match="name"):
            extract_field(b"{}", name)
    for data in (None, 5, ["{}"]):
        with pytest.raises(TypeError):
            extract_field(data, "usage")


def test_the_scanner_answers_ordinary_documents_and_declines_the_rest(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    native = sys.modules["velopt._native"]
    assert native.find_member(b'{"a": [1], "b":  22 }', "b") == (17, 19)
    assert native.find_member(b'{"a": 1}', "b") == (-1, -1)
    for declined in (
        b"",
        b"[]",
        b'{"a": 1',
        b'\xef\xbb\xbf{"a": 1}',
        b'{"a": 1}\0',
        b'{"a": "\xff"}',
    ):
        assert native.find_member(declined, "a") is None
    monkeypatch.setattr(optimized, "_with_json", None)  # must not be needed
    assert extract_field(b'{"a": [1], "b": 22}', "b") == 22
