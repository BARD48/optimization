import random

import pytest

from velopt.serialization.remembered_closer import (
    DEFAULT_PAIRS,
    Cursor,
    Pair,
    Span,
    baseline,
    scan_markup,
)


def reference(text, pairs):
    """Tries every position for every closer: nothing is shared with the code under test."""

    def escaped(at):
        head = text[:at]
        return (len(head) - len(head.rstrip("\\"))) % 2 == 1

    def closer(pair, content):
        for end in range(content + 1, len(text)):
            if (
                text[end : end + len(pair.closer)] == pair.closer
                and not escaped(end)
                and not (pair.tight and text[end - 1].isspace())
            ):
                return None if pair.one_line and "\n" in text[content:end] else end
        return None

    spans, plain, at = [], "", 0
    while at < len(text):
        if text[at] == "\\" and at + 1 < len(text):
            plain, at = plain + text[at + 1], at + 2
            continue
        for pair in pairs:
            content = at + len(pair.opener)
            if text[at:content] == pair.opener and (end := closer(pair, content)) is not None:
                if plain:
                    spans.append(Span("text", plain))
                spans.append(Span(pair.name, text[content:end]))
                plain, at = "", end + len(pair.closer)
                break
        else:
            plain, at = plain + text[at], at + 1
    return spans + ([Span("text", plain)] if plain else [])


class Counting(str):
    searched = 0

    def find(self, sub, start=0, end=None):
        at = super().find(sub, start, end)
        stop = at + len(sub) if at >= 0 else len(self) if end is None else end
        self.searched += max(0, stop - start)
        return at


PAIR_SETS = [
    DEFAULT_PAIRS,
    (Pair("strong", "**", "**"), Pair("em", "*", "*", tight=True)),
    (Pair("long", "[[", "]"), Pair("short", "[", "]", one_line=True)),
    (Pair("tag", "[", "**", tight=True, one_line=True), Pair("same", "*", "**")),
]


@pytest.mark.parametrize("pairs", PAIR_SETS)
def test_random_texts_scan_like_the_reference(pairs):
    draw = random.Random(len(pairs) * 7 + len(pairs[0].opener))
    alphabet = ["*", "*", "`", "[", "]", "\\", "a", " ", "\n"]
    for _ in range(1500):
        text = "".join(draw.choices(alphabet, k=draw.randrange(24)))
        expected = reference(text, pairs)
        assert scan_markup(text, pairs) == expected, repr(text)
        assert baseline.scan_markup(text, pairs) == expected, repr(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", []),
        ("\\", [("text", "\\")]),
        ("``", [("text", "``")]),
        ("`a`", [("code", "a")]),
        ("\\`a`", [("text", "`a`")]),
        ("`a\\`b`", [("code", "a\\`b")]),
        ("`a\\\\`", [("code", "a\\\\")]),
        ("**a **b**", [("strong", "a **b")]),
        ("`a\nb` `c`", [("text", "`a\nb"), ("code", " "), ("text", "c`")]),
        ("x [[y]] z", [("text", "x "), ("link", "y"), ("text", " z")]),
    ],
)
def test_hard_texts(text, expected):
    assert scan_markup(text) == [Span(*item) for item in expected]
    assert scan_markup(text) == reference(text, DEFAULT_PAIRS)


@pytest.mark.parametrize(
    "unit",
    ["*", "[[a ", "**a ", "`\n", "\\\\ **", " **"],
)
@pytest.mark.parametrize("count", [500, 4000])
def test_the_searched_characters_grow_with_the_length(unit, count):
    text = Counting(unit * count)
    scan_markup(text)
    # A closer cursor and a line cursor for each of three pairs, each reading the text once.
    assert text.searched <= 2 * len(DEFAULT_PAIRS) * len(text) + 100


def test_searching_anew_is_quadratic_on_the_same_text():
    text = Counting("[[a " * 1000)
    baseline.scan_markup(text)
    assert text.searched > 100 * len(text)


def test_a_cursor_searches_only_when_passed_and_remembers_the_end():
    asked = []
    text = "..x....x.."

    def search(start):
        asked.append(start)
        return text.find("x", start)

    cursor = Cursor(search)
    assert [cursor.at_or_after(n) for n in range(len(text))] == [2, 2, 2, 7, 7, 7, 7, 7, -1, -1]
    assert asked == [0, 3, 8]
    with pytest.raises(ValueError, match="go back"):
        cursor.at_or_after(0)


@pytest.mark.parametrize(
    "arguments", [("text", "a", "b"), ("x", "", "b"), ("x", "a", ""), ("x", "\\", "b")]
)
def test_bad_pairs_are_refused(arguments):
    with pytest.raises(ValueError):
        Pair(*arguments)
