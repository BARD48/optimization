import random

import pytest

from velopt.serialization.bulk_replace import baseline, fold_letters, letter_folder, optimized

LETTERS = {"ç": "c", "ğ": "g", "ı": "i", "İ": "I", "ß": "ss", "\u0301": "", "😀": ":)"}


def test_every_code_point():
    fold, usual = letter_folder(LETTERS), baseline.letter_folder(LETTERS)
    # Planes 3 to 16 hold no letters of ours, and all their characters are treated alike.
    text = "".join(map(chr, [*range(0x30000), *range(0x30000, 0x110000, 257)]))
    assert fold(text) == usual(text)
    for letter, new in LETTERS.items():
        assert fold(letter) == new and fold(f"a{letter}{letter}b") == f"a{new}{new}b"


def test_random_mappings_and_texts():
    pick = random.Random(1)
    alphabet = "abcdeé"
    ways = set()
    for _ in range(1500):
        letters = {
            letter: "".join(pick.choices(alphabet, k=pick.randrange(4)))
            for letter in pick.sample(alphabet, pick.randrange(6))
        }
        ways.add(optimized._in_safe_order(letters) is None)
        text = "".join(pick.choices(alphabet + "xyz", k=pick.randrange(30)))
        assert fold_letters(text, letters) == baseline.fold_letters(text, letters)
    assert ways == {True, False}


@pytest.mark.parametrize(
    ("letters", "text", "expected"),
    [
        ({"a": "b", "b": "c"}, "abc", "bcc"),
        ({"b": "c", "a": "b"}, "abc", "bcc"),
        ({"a": "bb", "b": "cc", "c": "d"}, "abc", "bbccd"),
        ({"a": "b", "b": "a"}, "abba", "baab"),
        ({"a": "aa"}, "aba", "aabaa"),
        ({"a": "ab", "b": ""}, "ab", "ab"),
        ({"a": "a", "b": "a"}, "ab", "aa"),
        ({"a": ""}, "aaa", ""),
        ({}, "abc", "abc"),
    ],
)
def test_outputs_are_not_replaced_again(letters, text, expected):
    assert baseline.fold_letters(text, letters) == expected
    assert fold_letters(text, letters) == expected


def test_a_chain_has_an_order_and_a_circle_has_none():
    chain = {chr(code): chr(code + 1) for code in range(ord("a"), ord("k"))}
    steps = optimized._in_safe_order(chain)
    assert [letter for letter, _ in steps] == list("jihgfedcba")
    assert optimized._in_safe_order({**chain, "k": "a"}) is None


def test_many_letters_use_the_table(monkeypatch):
    many = {chr(0x400 + n): "x" for n in range(optimized.MANY_LETTERS + 1)}
    text = "".join(many) + "abc"
    asked = []
    order = optimized._in_safe_order
    monkeypatch.setattr(optimized, "_in_safe_order", lambda m: asked.append(len(m)) or order(m))
    assert fold_letters(text, many) == baseline.fold_letters(text, many)
    assert not asked
    many.popitem()
    assert fold_letters(text, many) == baseline.fold_letters(text, many)
    assert asked == [optimized.MANY_LETTERS]


def test_later_changes_to_the_mapping_have_no_effect():
    for letters in ({"a": "b"}, {"a": "b", "b": "a"}):
        fold = letter_folder(letters)
        letters["a"] = "x"
        assert fold("a") == "b"


@pytest.mark.parametrize("letters", [{"": "a"}, {"ab": "c"}, {"a": None}, {"a": 98}, {97: "b"}])
def test_a_wrong_mapping(letters):
    with pytest.raises(ValueError, match="one character"):
        letter_folder(letters)
