import random
import re

import pytest

from velopt.indexing.forward_replace import Repair, baseline, replace_forward
from velopt.indexing.forward_replace.benchmark import bare_quote


def by_pattern(pattern, replacement):
    compiled = re.compile(pattern)

    def find(text, position):
        match = compiled.search(text, position)
        return Repair(*match.span(), match.expand(replacement)) if match else None

    return find


INDEPENDENT = [
    bare_quote,
    by_pattern(r"a", "xyz"),
    by_pattern(r"b+", "-"),
    by_pattern(r"&(?!\w+;)", "&amp;"),
    by_pattern(r"  +", " "),
    by_pattern(r"a(?!!)", "a!"),
    by_pattern(r"[ab]", ""),
]


@pytest.mark.parametrize("find", INDEPENDENT)
def test_independent_repairs_end_as_when_starting_over(find):
    pick = random.Random(21)
    for _ in range(300):
        text = "".join(pick.choices('ab&; "\\!', k=pick.randrange(25)))
        assert replace_forward(text, find) == baseline.replace_with_restart(text, find)


def test_repairs_that_make_new_defects_differ_as_documented():
    pair = by_pattern(r"  ", " ")
    assert baseline.replace_with_restart("a    b", pair) == ("a b", 3)
    assert replace_forward("a    b", pair) == ("a  b", 2)
    run = by_pattern(r"  +", " ")
    assert baseline.replace_with_restart("a    b", run)[0] == replace_forward("a    b", run)[0]


def test_a_rule_that_finds_its_own_output_ends():
    find = by_pattern(r"&", "&amp;")
    with pytest.raises(RuntimeError, match="50 repairs"):
        baseline.replace_with_restart("a & b", find, most=50)
    assert replace_forward("a & b & c", find) == ("a &amp; b &amp; c", 2)


def test_endless_insertions_end():
    asked = []

    def find(text, position):
        asked.append(position)
        return Repair(position, position, "-")

    assert replace_forward("abc", find) == ("-a-b-c-", 4)
    assert asked == [0, 1, 2, 3]
    assert replace_forward("", find) == ("-", 1)


def test_insertions_and_replacements_keep_their_places():
    repairs = [Repair(1, 1, "<"), Repair(2, 4, "**"), Repair(4, 4, ">"), Repair(6, 6, "!")]

    def find(text, position):
        return next((repair for repair in repairs if repair.start >= position), None)

    assert replace_forward("abcdef", find) == ("a<b**>ef!", 4)


def test_find_always_sees_the_original_text_and_moves_forward():
    seen = []

    def find(text, position):
        seen.append((text, position))
        at = text.find("x", position)
        return Repair(at, at + 1, "xx") if at >= 0 else None

    assert replace_forward("x.x", find) == ("xx.xx", 2)
    assert seen == [("x.x", 0), ("x.x", 1), ("x.x", 3)]


@pytest.mark.parametrize("repair", [(0, 1), (2, 1), (2, 9), (-1, 2)])
def test_a_repair_in_an_impossible_place_is_refused(repair):
    repairs = iter([Repair(0, 1, "b"), Repair(*repair, "c")])
    with pytest.raises(ValueError, match="is not between 1 and the end"):
        replace_forward("abc", lambda text, position: next(repairs))


def test_nothing_to_repair():
    assert replace_forward("abc", lambda text, position: None) == ("abc", 0)
