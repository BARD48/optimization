import random
import re

import pytest

from velopt.io.hold_back import ForbiddenText, HoldBack
from velopt.io.hold_back.baseline import CheckAtEnd


def run(check, chunks, most_held=None):
    """What was released before the end or the match, and what the match was."""
    released = []
    try:
        for chunk in chunks:
            released.append(check.feed(chunk))
            if most_held is not None:
                assert check.held <= most_held
        released.append(check.finish())
    except ForbiddenText as error:
        return "".join(released) + error.clean, error.found, error.position
    return "".join(released), None, None


def cut(pick, text):
    chunks = []
    while text:
        size = pick.randint(1, 7)
        chunks.append(text[:size])
        text = text[size:]
    return chunks


CASES = [
    (r"abc", 3),
    (r"ab|abc|bca", 3),
    (r"a", 1),
    (r"a{2,4}b", 5),
    (r"(?<!a)bb(?!c)", 4),
    (r"\bab\b", 4),
    (r"^ab", 3),
    (r"ab$", 4),
    (r"\Aab|cc\Z", 3),
    (r"(?<=ca)b", 3),
]


@pytest.mark.parametrize(("pattern", "longest"), CASES)
def test_same_as_searching_the_whole_text(pattern, longest):
    compiled, pick = re.compile(pattern), random.Random(pattern)
    hits = 0
    for _ in range(400):
        text = "".join(pick.choices("abc \n", k=pick.randint(0, 14)))
        expected = run(CheckAtEnd(compiled), [text])
        hits += expected[1] is not None
        for chunks in (cut(pick, text), list(text), [text]):
            assert run(HoldBack(compiled, longest), chunks, longest - 1) == expected, chunks
    assert 0 < hits < 400


def test_every_cut_in_two():
    text = "one two password three"
    for at in range(len(text) + 1):
        result = run(HoldBack.for_terms(["password"]), [text[:at], text[at:]])
        assert result == ("one two ", "password", 8)


def test_nothing_forbidden_is_ever_released():
    pick = random.Random(9)
    for _ in range(200):
        text = "".join(pick.choices("sec", k=20)) + "secsec"
        check, released = HoldBack.for_terms(["secsec", "ccc"]), ""
        with pytest.raises(ForbiddenText) as caught:
            for letter in text:
                released += check.feed(letter)
        found = caught.value
        assert text[found.position :].startswith(found.found)
        assert released + found.clean == text[: found.position]


def test_text_is_released_as_early_as_possible():
    check = HoldBack.for_terms(["12345", "ab"])
    assert check.feed("xy") == ""
    assert check.feed("zuvw") == "xy"
    assert check.held == 4
    assert check.feed("") == ""
    assert check.finish() == "zuvw"
    assert check.held == 0


def test_a_single_character_needs_no_delay():
    check = HoldBack.for_terms(["#"])
    assert check.feed("abc") == "abc" and check.held == 0


def test_terms_are_literal_and_case_can_be_ignored():
    assert run(HoldBack.for_terms(["a.c"]), ["abc"])[1] is None
    turkish = HoldBack.for_terms(["ŞİFRE"], ignore_case=True)
    assert run(turkish, ["bir şi", "FRe"]) == ("bir ", "şiFRe", 4)
    assert run(HoldBack.for_terms(["key"], ignore_case=True), ["my K", "Ey"]) == ("my ", "KEy", 3)
    assert run(HoldBack.for_terms(["ab", "abc"]), ["xabcx"])[1] == "abc"


def test_the_object_ends_with_its_text():
    done = HoldBack.for_terms(["x"])
    assert done.finish() == ""
    hit = HoldBack.for_terms(["x"])
    with pytest.raises(ForbiddenText):
        hit.feed("x")
    for check in (done, hit):
        with pytest.raises(RuntimeError):
            check.feed("a")
        with pytest.raises(RuntimeError):
            check.finish()


def test_wrong_arguments():
    for terms in ([], [""], ["a", ""]):
        with pytest.raises(ValueError):
            HoldBack.for_terms(terms)
    with pytest.raises(ValueError):
        HoldBack(re.compile("a"), 0)
    with pytest.raises(ValueError):
        HoldBack(re.compile("a*"), 3)
