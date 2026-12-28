import random
import re

import pytest

from velopt.indexing.empty_match_pattern import baseline, find_empty_matches, safe_remove_pattern

PARTS = ["a", "b+", "ab", "a+?b", r"\bc", "(?:a|bc)", "c(?=a)", "[ab]c?"]


def test_the_text_and_the_pieces_found_are_those_of_the_optional_form():
    pick = random.Random(28)
    for _ in range(300):
        parts = pick.choices(PARTS, k=pick.randint(1, 4))
        optional, safe = baseline.optional_parts_pattern(parts), safe_remove_pattern(parts)
        for _ in range(5):
            text = "".join(pick.choices("abc ", k=pick.randrange(15)))
            assert safe.sub("", text) == optional.sub("", text), (parts, text)
            assert [match.span() for match in safe.finditer(text)] == [
                match.span() for match in optional.finditer(text) if match.group()
            ]


def test_substitutions_happen_only_where_something_is_removed():
    parts = [r"\[\d+\]", r"<[^>]*>"]
    text = "one[1]<b> two <i>three" + " word" * 100
    cleaned, count = safe_remove_pattern(parts).subn("", text)
    assert count == 2 and cleaned == "one two three" + " word" * 100
    assert baseline.optional_parts_pattern(parts).subn("", text)[1] > 500


def test_a_replacement_is_not_scattered_over_the_text():
    parts = ["x", "y"]
    assert safe_remove_pattern(parts).sub("-", "a xy b y") == "a - b -"
    assert baseline.optional_parts_pattern(parts).sub("-", "ab") == "-a-b-"


def test_flags_apply_to_all_parts():
    pattern = safe_remove_pattern(["dr", "prof"], re.IGNORECASE)
    assert pattern.sub("", "DR Prof x") == "  x"


@pytest.mark.parametrize(
    ("parts", "reason"),
    [
        ([], "at least one"),
        (["a", "b*"], r"'b\*' can match nothing"),
        (["a", r"\b"], "can match nothing"),
        (["(?=x)"], "can match nothing"),
        (["(a)"], "capturing group"),
        (["(?P<name>a)"], "capturing group"),
    ],
)
def test_parts_that_would_bring_the_problem_back_are_refused(parts, reason):
    with pytest.raises(ValueError, match=reason):
        safe_remove_pattern(parts)


def test_the_helper_tells_the_two_kinds_apart():
    harmless = ["a", r"\d+", "a|b", "(?:a|b)c?", r"\bword\b", r"\s", "[^x]", "a{1,3}"]
    harmful = ["", "a*", "a?", "(?:a)?(?:b)?", "a|", "$", "^", r"\b", "(?=x)", "(?!x)", r"\d*\s*"]
    assert find_empty_matches(harmless) == []
    assert find_empty_matches(harmful) == harmful
    assert find_empty_matches([re.compile("a*"), "b"]) == ["a*"]
    assert find_empty_matches([]) == []


def test_a_rare_context_needs_its_own_sample():
    pattern = "(?=two words)"
    assert find_empty_matches([pattern]) == []
    assert find_empty_matches([pattern], ["these are two words"]) == [pattern]


def test_an_invalid_pattern_is_an_error():
    with pytest.raises(re.error):
        find_empty_matches(["("])
    with pytest.raises(re.error):
        safe_remove_pattern(["["])
