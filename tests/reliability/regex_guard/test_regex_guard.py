import random
import re

import pytest

from velopt.reliability.regex_guard import (
    InputTooLong,
    UnsafePattern,
    baseline,
    check_pattern,
    compile_guarded,
    optimized,
)

BAD = [
    r"(a+)+$",
    r"(a*)*",
    r"(a+)*b",
    r"(?:a|a)*",
    r"(a|aa)+",
    r"(a|a?)+",
    r"([a-z]+)*x",
    r"(\w+\s?)*$",
    r"(\s+|\n)+$",
    r"(.*)*",
    r"(.*,)*x",
    r"(.*a){10}",
    r"(x+x+)+y",
    r"(a+?)+?b",
    r"(a{1,5}){1,5}b",
    r"((a?)*b)*c",
    r"((?:a?|b?)c)*d",
    r"^(([a-z])+.)+[A-Z]([a-z])+$",
    r"([a-zA-Z0-9])(([\-.]|[_]+)?([a-zA-Z0-9]+))*(@){1}[a-z0-9]+[.]{1}(([a-z]{2,3})|([a-z]{2,3}))$",
    r"(?=(a+)+$)b",
    r"x(?<!(a|a))(?!(b*)*c)",
    r"\d+\d+",
    r"\s*\s*$",
    r"\s*(.*)$",
    r".*.*=.*",
    r"(.*)=(.*)",
    r"\w+\d+x",
    r"a*b?a*x",
    r"a*(b|c?)a*x",
    r"[^a]+\W+x",
    r"[\x00-\U0010ffff]+é+x",
    r"(a?){50}a{50}",
    r"(a|b?){2,}c",
    "a?" * 30 + "a" * 30,
    "(?:|)" * 12 + "a",
    "y".join(["(?:" + "|".join(f"[a{chr(98 + n)}]x" for n in range(20)) + ")"] * 3) + "z",
    r"(a)\1",
    r"(?P<n>a)(?P=n)",
    r"(a)?(?(1)b|c)",
    r"(?i)a+A+x",
    r"(?i:a+)A+x",
    r"(?i)k+\u212a+x",
    r"(?i)\u017f+s+x",
    r"(?i)é+É+x",
    r"(?s).+\n+x",
    b"(a+)+",
    rb"(?L)\w+-+x",
    rb"\W+\xe9+",
]
GOOD = [
    "",
    "abc",
    r"a+b+c+",
    r"(a+b)+",
    r"^\d{4}-\d{2}-\d{2}$",
    r"\d{1,3}(\.\d{1,3}){3}",
    r"[\w.+-]+@[\w-]+\.[\w.-]+",
    r"^\s+|\s+$",
    r"(\w+\s)*\w+$",
    r"(\S+) (\S+) (\S+) (\S+)",
    r'^(\S+) (\S+) \[([^\]]+)\] "(\S+) ([^"]*)" (\d+) (\d+)$',
    r"https?://[^\s/]+/\S*",
    r'"(?:[^"\\]|\\.)*"',
    r"(?s)/\*.*?\*/",
    r"ERROR.*timeout",
    r"([^=]*)=(.*)",
    r"[a-z]+(?:-[a-z]+)*",
    r"^v?(\d+)\.(\d+)(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?$",
    r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?",
    r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), \d{2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug) \d{4}",
    r"(foo|bar|baz)+",
    r"(?i)error|warning|critical",
    r"[0-9a-f]{64}",
    r"(?<!\d)\d{3}(?!\d)",
    r"(a|b)*c",
    r"(?:(?=x)a)*",
    r"a{0}b+",
    r"a++b",
    r"(?>a+)b",
    r"\d+\D+",
    r"\w+\W+\w+$",
    r"\s+\S+\s+",
    r"a+(?i:b+)c",
    r"(?i)k+s+i+",
    r"(?a:\w+)é+",
    r"(?x) \d+  # a number",
    r".+\n+x",
    rb"\d+-\w+",
    rb"[\x80-\xff]+a",
]


@pytest.mark.parametrize("pattern", BAD)
def test_known_bad_patterns_are_refused(pattern):
    with pytest.raises(UnsafePattern) as caught:
        check_pattern(pattern)
    assert "inspected" not in str(caught.value)


@pytest.mark.parametrize("pattern", GOOD)
def test_known_good_patterns_are_accepted(pattern):
    check_pattern(pattern)


# --- An independent judge: a backtracking matcher that explores everything and counts -----------


class TooMany(Exception):
    pass


def random_node(pick, depth):
    kind = pick.choice(["char"] * 2 + ["row"] * 3 + ["choice"] * 2 + ["repeat"] * 3)
    if depth == 0 or kind == "char":
        return ("char", pick.choice(["a", "b", "ab"]))
    if kind == "repeat":
        least, most = pick.choice([(0, None), (1, None), (0, 1), (0, None), (2, 2)])
        return ("repeat", least, most, random_node(pick, depth - 1))
    return (kind, [random_node(pick, depth - 1) for _ in range(pick.randint(2, 3))])


def as_pattern(node):
    if node[0] == "char":
        return node[1] if len(node[1]) == 1 else f"[{node[1]}]"
    if node[0] == "row":
        return "".join(map(as_pattern, node[1]))
    if node[0] == "choice":
        # Groups keep the parser from merging equal branches, which would remove ways.
        return "(?:" + "|".join(f"({as_pattern(branch)})" for branch in node[1]) + ")"
    _, least, most, inner = node
    sign = {(0, None): "*", (1, None): "+", (0, 1): "?", (2, 2): "{2}"}[least, most]
    return f"(?:{as_pattern(inner)}){sign}"


def steps(node, text, limit):
    """Characters compared until every way from the start of the text has failed."""
    count = 0

    def walk(node, at, then):
        nonlocal count
        if node[0] == "char":
            count += 1
            if count > limit:
                raise TooMany
            if at < len(text) and text[at] in node[1]:
                then(at + 1)
        elif node[0] == "row":
            follow(node[1], at, then)
        elif node[0] == "choice":
            for branch in node[1]:
                walk(branch, at, then)
        else:
            repeat(node, 0, at, None, then)

    def follow(nodes, at, then):
        if nodes:
            walk(nodes[0], at, lambda end: follow(nodes[1:], end, then))
        else:
            then(at)

    def repeat(node, done, at, before, then):
        _, least, most, inner = node
        if done < least or ((most is None or done < most) and at != before):
            walk(inner, at, lambda end: repeat(node, done + 1, end, at, then))
        if done >= least:
            then(at)

    walk(node, 0, lambda end: None)
    return count


WORDS = ["a", "b", "ab", "aab", "abb"]


def grows_badly(node):
    """More than linear growth on some repeated word."""
    for word in WORDS:
        short, long = (word * 24)[:12], (word * 24)[:36]
        try:
            before = steps(node, short, 4_000)
            if steps(node, long, 4_000) > 4 * before + 60:
                return True
        except TooMany:
            return True
    return False


@pytest.mark.parametrize("seed", range(5))
def test_the_verdict_agrees_with_counted_steps_on_random_patterns(seed):
    pick = random.Random(seed)
    accepted = refused = harmless = 0
    for _ in range(60):
        node = random_node(pick, 3)
        pattern = as_pattern(node)
        try:
            check_pattern(pattern)
        except UnsafePattern:
            refused += 1
            harmless += not grows_badly(node)
        else:
            accepted += 1
            assert not grows_badly(node), pattern  # this is the promise
    assert accepted > 10 and refused > 5
    assert harmless < refused * 2 / 3  # refusing everything would be easy


# --- Everything else ----------------------------------------------------------------------------


def test_flags_given_apart_from_the_pattern_count():
    check_pattern("a+A+x")
    with pytest.raises(UnsafePattern):
        check_pattern("a+A+x", re.IGNORECASE)
    check_pattern(r".+\n+x")
    with pytest.raises(UnsafePattern):
        check_pattern(r".+\n+x", re.DOTALL)
    check_pattern(r"é+\w+x", re.ASCII)
    with pytest.raises(UnsafePattern):
        check_pattern(r"é+\w+x")


def test_an_invalid_pattern_is_the_usual_error():
    for pattern in ("(", "a**", "[b-a]", "(?P<1>a)"):
        with pytest.raises(re.error):
            check_pattern(pattern)


@pytest.mark.parametrize(
    ("pattern", "options"),
    [
        ("a" * 1001, {}),
        ("ab" * 400, {}),
        ("[ab]{250}[ab]{250}[ab]", {}),
        ("(" * 9000 + ")" * 9000, {"max_length": 20_000}),
    ],
)
def test_what_is_too_large_to_judge_is_refused(pattern, options):
    with pytest.raises(UnsafePattern, match=r"longer|complex|deeply"):
        check_pattern(pattern, **options)


@pytest.mark.parametrize("parser", [None, object()])
def test_without_the_parser_everything_is_refused(monkeypatch, parser):
    monkeypatch.setattr(optimized, "_parser", lambda: parser)
    with pytest.raises(UnsafePattern, match="no way to inspect"):
        check_pattern("abc")


def test_a_parser_that_answers_differently_is_not_trusted(monkeypatch):
    class Changed:
        @staticmethod
        def parse(pattern, flags):
            return [("LITERAL", 97)]

    monkeypatch.setattr(optimized, "_parser", lambda: Changed)
    with pytest.raises(UnsafePattern, match="cannot be inspected"):
        check_pattern("abc")


def test_a_guarded_pattern_finds_the_same_and_bounds_its_input():
    guarded = compile_guarded(r"(\d+)-(\w+)", max_input=20)
    text = "see 12-ab, 13-cd"
    assert guarded.search(text).groups() == re.search(r"(\d+)-(\w+)", text).groups()
    assert guarded.match(text) is None and guarded.fullmatch("1-a").group() == "1-a"
    assert guarded.search("1" * 20) is None
    for method in (guarded.search, guarded.match, guarded.fullmatch):
        with pytest.raises(InputTooLong, match="21"):
            method("1" * 21)
    assert compile_guarded(rb"a+", re.IGNORECASE).search(b"xAa").group() == b"Aa"
    with pytest.raises(UnsafePattern):
        compile_guarded(r"(a+)+")
    with pytest.raises(ValueError):
        compile_guarded("a", max_input=0)


def test_the_usual_way():
    assert baseline.search("b+", "abc") and not baseline.search("x", "abc")
