import json
import random

import pytest

from velopt.serialization.pass_through import baseline, forward_body


def first_value_wins(body):
    """A receiver that takes the first of several values of a name."""

    def pairs(members):
        chosen = {}
        for name, value in members:
            chosen.setdefault(name, value)
        return chosen

    return json.loads(body, object_pairs_hook=pairs)


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b' {"a" : 1.50, "b":"\\u00e9\\/",\n"c": [1e2, -0, 0.1000]} \r\n',
        '{"ç": "ğ", "a": {"a": 1}}'.encode(),
        b'{"a": 12345678901234567890123, "b": 1e400}',
    ],
)
def test_unchanged_bodies_keep_every_byte(body):
    assert forward_body(body) is body
    assert forward_body(body, {}) is body
    assert forward_body(body, None, check=lambda document: None) is body
    assert forward_body(bytearray(body)) == body


def test_a_member_that_already_has_its_value_is_no_change():
    body = b'{ "limit" : 5 , "tags": ["a", {"b": null}] }'
    assert forward_body(body, {"limit": 5}) is body
    assert forward_body(body, {"tags": ["a", {"b": None}], "limit": 5}) is body


@pytest.mark.parametrize(
    ("present", "wanted"),
    [("1", True), ("true", 1), ("1", 1.0), ("0", False), ("0.0", -0.0), ("[1]", [True]),
     ("null", 0), ('"1"', 1), ("NaN", float("nan"))],
)  # fmt: skip
def test_equal_in_python_is_not_equal_in_json(present, wanted):
    sent = forward_body(b'{"x": ' + present.encode() + b"}", {"x": wanted})
    assert sent == json.dumps({"x": wanted}, separators=(",", ":")).encode()


def test_a_changed_body_equals_decoding_and_encoding():
    pick = random.Random(2)
    values = [None, True, 1, -2.5, "é\n", [], {}, [1, {"a": "b"}], "x" * 50]
    for _ in range(300):
        document = {str(n): pick.choice(values) for n in pick.sample(range(12), 6)}
        changes = {str(n): pick.choice(values) for n in pick.sample(range(12), 2)}
        body = json.dumps(document, ensure_ascii=pick.random() < 0.5).encode()
        sent = forward_body(body, changes)
        assert json.dumps(json.loads(sent)) == json.dumps({**document, **changes})
        if sent is not body:
            assert sent == baseline.forward_body(body, changes)


@pytest.mark.parametrize(
    "body",
    [
        b'{"mode": "delete", "mode": "read"}',
        b'{"mode": "delete", "\\u006dode": "read"}',
        b'{"mode": "read", "inner": [{"x": {"a": 1, "a": 2}}]}',
    ],
)
def test_the_check_judges_what_any_receiver_reads(body):
    seen = []
    sent = forward_body(body, check=lambda document: seen.append(json.dumps(document)))
    assert sent != body
    assert json.dumps(first_value_wins(sent)) == json.dumps(json.loads(sent)) == seen[0]


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "utf-16-le", "utf-32-be"])
def test_other_encodings_are_written_again(encoding):
    body = '{"a": "é"}'.encode(encoding)
    assert forward_body(body) == baseline.forward_body(body) == b'{"a":"\\u00e9"}'


def test_encoded_surrogates_are_written_as_escapes():
    body = b'{"a": "\xed\xa0\x80"}'
    assert forward_body(body) == baseline.forward_body(body) == b'{"a":"\\ud800"}'


def test_the_check_sees_the_changes_and_can_refuse():
    class Refused(Exception):
        pass

    def check(document):
        if document["limit"] > 10:
            raise Refused(document["limit"])

    body = b'{"limit": 50}'
    with pytest.raises(Refused):
        forward_body(body, check=check)
    assert forward_body(body, {"limit": 10}, check=check) == b'{"limit":10}'
    with pytest.raises(Refused):
        forward_body(b'{"limit": 1}', {"limit": 11}, check=check)


@pytest.mark.parametrize(
    "body", [b"", b"[]", b"1", b'"a"', b"null", b'{"a":1', b'{"a":1}}', b'{"\xff":1}']
)
def test_a_body_that_is_no_object(body):
    with pytest.raises(ValueError):
        forward_body(body)
    with pytest.raises(ValueError):
        baseline.forward_body(body)


def test_a_change_json_cannot_hold():
    with pytest.raises(TypeError):
        forward_body(b"{}", {"a": object()})
