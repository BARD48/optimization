import random

import pytest

from velopt.serialization.split_units import split_bounded
from velopt.serialization.split_units.benchmark import LIMIT, SUITE


def in_bytes(piece):
    return len(piece.encode())


def checked(text, limit, measure=len):
    parts = split_bounded(text, limit, measure=measure)
    assert "".join(parts) == text
    assert all(parts) and all(measure(part) <= limit for part in parts)
    assert parts == split_bounded(text, limit, measure=measure)
    return parts


def test_what_fits_stays_whole():
    assert split_bounded("", 5) == []
    assert split_bounded("hello", 5) == ["hello"]
    assert split_bounded("a\n\nb", 4) == ["a\n\nb"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("one two. x\n\nab cd. e\nfgh", ["one two. x\n\n", "ab cd. e\nfgh"]),  # paragraph
        ("one two. x\nab cd. efgh ijk", ["one two. x\n", "ab cd. efgh ijk"]),  # line
        ("one two. xy ab cd efgh ijk", ["one two. ", "xy ab cd efgh ", "ijk"]),  # sentence
        ("one two xyz ab cdefgh", ["one two xyz ab ", "cdefgh"]),  # word
        ("abcdefghijklmnopqrstuvwxyz", ["abcdefghijklmnop", "qrstuvwxyz"]),  # character
    ],
)
def test_the_strongest_border_wins(text, expected):
    assert checked(text, 16) == expected


def test_a_strong_border_far_ahead_does_not_make_tiny_parts():
    # The paragraph ends after two characters; a cut between words fills the part.
    assert checked("a\n\nbbb ccc ddd eee fff", 16) == ["a\n\nbbb ccc ddd ", "eee fff"]
    # Without another border it is the best one.
    assert checked("a\n\n" + "b" * 20, 16) == ["a\n\n", "b" * 16, "b" * 4]


@pytest.mark.parametrize("ending", ['."', ".)", "!", "?”", "…"])
def test_a_sentence_can_end_with_a_quote_or_a_bracket(ending):
    first = f"xx yy zz aa{ending} "
    assert checked(first + "bb cc dd ee", len(first) + 4)[0] == first


def test_sentences_without_spaces():
    assert checked("今天天气很好。我们去公园散步", 10) == ["今天天气很好。", "我们去公园散步"]


def test_a_number_is_not_the_end_of_a_sentence():
    assert checked("it costs 1.25 euro", 14) == ["it costs 1.25 ", "euro"]


def test_line_ends_and_accents_stay_together():
    assert checked("abcdef\r\nxyz", 7) == ["abcdef", "\r\nxyz"]
    assert checked("abce\u0301fgh", 4) == ["abc", "e\u0301fg", "h"]
    family = "\U0001f468\u200d\U0001f469"
    assert checked("ab" + family + "cd", 4) == ["ab", family + "c", "d"]
    # If a character with its accents is larger than the limit, the limit wins.
    assert checked("e" + "\u0301" * 5, 3) == ["e\u0301\u0301", "\u0301\u0301\u0301"]
    assert checked("\r\n", 1) == ["\r", "\n"]


def test_random_texts_with_every_limit():
    pick = random.Random(13)
    for _ in range(40):
        text = "".join(pick.choices("abç漢é\u0301. \n\r\t!)", k=pick.randint(0, 80)))
        for limit in (1, 3, 7, 20, 79):
            checked(text, limit)
            if limit > 2:
                checked(text, limit, in_bytes)


def test_there_are_not_more_parts_than_necessary():
    pick = random.Random(4)
    text = "".join(pick.choices(["word ", "longer ", "end. ", "line\n", "para.\n\n"], k=2000))
    assert len(checked(text, 100)) <= 2 * len(text) / 100 + 1


def test_a_given_measure_is_the_limit_that_counts():
    text = "süße Grüße. " * 30
    parts = checked(text, 50, in_bytes)
    assert min(map(in_bytes, parts[:-1])) > 25
    assert [
        len(part.split()) for part in checked("a b c d e f g", 3, lambda s: len(s.split()))
    ] == [
        3,
        3,
        1,
    ]


def test_a_measure_is_not_called_for_the_whole_text_again_and_again():
    seen = []

    def measure(piece):
        seen.append(len(piece))
        return len(piece)

    text = "some words " * 5000
    parts = checked(text, 100, measure)
    assert max(seen) <= 200
    assert len(seen) <= 2 * 12 * len(parts)


def test_a_measure_that_shrinks_with_more_text_never_breaks_the_limit():
    # Like a tokenizer that has one symbol for "abcd" but not for "abc".
    def symbols(piece):
        return len(piece.replace("abcd", "#").replace("x ", "#"))

    pick = random.Random(8)
    for _ in range(100):
        checked("".join(pick.choices(["abcd", "abc", "x ", "\n"], k=60)), 5, symbols)


def test_wrong_limits_are_refused():
    for limit in (0, -1):
        with pytest.raises(ValueError, match="at least 1"):
            split_bounded("text", limit)
    with pytest.raises(ValueError, match="character at 2"):
        split_bounded("ab漢", 2, measure=in_bytes)


@pytest.mark.parametrize("unit", ["\n", " ", ".", "'", ".'", "\n ", "\r", "\u0301", "a", "。"])
def test_texts_of_one_repeated_thing(unit):
    text = unit * (40_000 // len(unit))
    assert 20 <= len(checked(text, 2_000)) <= 45
    # One large window: a pattern that goes back and forth would take minutes here.
    assert len(checked(text, 39_999)) <= 3


def test_the_benchmark_keeps_the_limit_and_the_words():
    documents = SUITE.datasets["small"]()
    trusted, sliced, split = (variant.run(documents) for variant in SUITE.variants)
    assert SUITE.equivalent(trusted, split) and SUITE.equivalent(trusted, sliced)
    assert SUITE.observe(trusted)["longest_part"] > LIMIT
    assert SUITE.observe(sliced)["words_cut"] > 0
    assert SUITE.observe(split)["words_cut"] == 0
    assert SUITE.observe(split)["longest_part"] <= LIMIT
