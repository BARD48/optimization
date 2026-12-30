import base64
import json
import random

import pytest

from velopt.serialization.prepared_parts import Prepared, baseline, join_document, optimized

OPTIONS = [
    {},
    {"ensure_ascii": False},
    {"separators": (",", ":")},
    {"indent": 2},
    {"sort_keys": True, "separators": (" , ", " : ")},
]


def random_document(pick, prepared, depth=0):
    kind = pick.randrange(8 if depth < 3 else 5)
    if kind == 0:
        return pick.choice([None, True, 3, -0.5, float("inf")])
    if kind == 1:
        return pick.choice(["", '"', "é", "\\", "\x7f", "</a>", "😀"])
    if kind < 5:
        return pick.choice(prepared)
    if kind == 5:
        return [random_document(pick, prepared, depth + 1) for _ in range(pick.randrange(5))]
    names = pick.sample(["b", "a", "ç", '"', "", "z"], 3)
    return {name: random_document(pick, prepared, depth + 1) for name in names}


@pytest.mark.parametrize("options", OPTIONS, ids=str)
def test_the_bytes_are_those_of_the_serializer(options):
    pick = random.Random(3)
    prepared = [Prepared(base64.b64encode(pick.randbytes(n))) for n in (0, 1, 2, 50, 3000)]
    for _ in range(150):
        document = random_document(pick, prepared)
        expected = baseline.join_document(document, **options)
        assert join_document(document, **options) == expected


def test_a_prepared_value_alone_and_none_at_all():
    assert join_document(Prepared("abc")) == b'"abc"'
    assert join_document({"a": [1, "é"]}) == json.dumps({"a": [1, "é"]}).encode()


def test_every_character_is_either_written_as_it_is_or_refused():
    for code in [*range(0x250), 0x2028, 0xD800, 0xFFFF, 0x1F600]:
        text = "a" + chr(code) + "b"
        if json.dumps(text) == f'"{text}"':
            assert join_document([Prepared(text)]) == json.dumps([text]).encode()
        else:
            with pytest.raises(ValueError, match="need escaping"):
                Prepared(text)


def test_every_byte_is_either_written_as_it_is_or_refused():
    accepted = set()
    for code in range(256):
        try:
            accepted |= set(Prepared(bytes([code])).data)
        except ValueError:
            continue
    assert accepted == set(range(0x20, 0x7F)) - {ord('"'), ord("\\")}


def test_content_is_kept_when_the_source_changes_later():
    source = bytearray(b"abcd")
    prepared = Prepared(source)
    source[0] = ord('"')
    assert join_document(prepared) == b'"abcd"'


def test_a_document_that_holds_the_stand_in_word(monkeypatch):
    words = iter(["same", "same", "other"])
    monkeypatch.setattr(optimized.secrets, "token_hex", lambda size: next(words))
    assert join_document({"a": "other", "b": Prepared("x")}) == b'{"a": "other", "b": "x"}'
    # The word is met as a value first and then as a name; both times another word is taken.
    monkeypatch.setattr(optimized.secrets, "token_hex", lambda size: next(words))
    words = iter(["same", "same", "other"])
    assert join_document(["same", Prepared("x"), {"same": 1}]) == b'["same", "x", {"same": 1}]'


def test_text_that_only_looks_like_the_word_is_left_alone(monkeypatch):
    monkeypatch.setattr(optimized.secrets, "token_hex", lambda size: "word")
    document = ['"word"', "word ", 'a"word"', Prepared("x")]
    assert join_document(document) == json.dumps([*document[:3], "x"]).encode()


def test_other_types_go_to_the_callers_hook():
    document = {"when": 1 + 2j, "data": Prepared("QUJD")}
    assert join_document(document, default=str) == b'{"when": "(1+2j)", "data": "QUJD"}'
    # The hook may itself return a prepared value.
    assert join_document([b"ABC"], default=lambda v: Prepared(base64.b64encode(v))) == b'["QUJD"]'
    with pytest.raises(TypeError, match="complex"):
        join_document(document)


def test_errors_of_the_serializer_pass():
    loop = [Prepared("a")]
    loop.append(loop)
    with pytest.raises(ValueError, match="Circular"):
        join_document(loop)
    with pytest.raises(TypeError):
        join_document({Prepared("a"): 1})
    with pytest.raises(UnicodeEncodeError):
        join_document("\ud800", ensure_ascii=False)
