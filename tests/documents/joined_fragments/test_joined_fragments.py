import random

import pytest

from velopt.documents.joined_fragments import check_coverage, join_fragments, reading_vocabulary
from velopt.documents.joined_fragments.baseline import close_spaced_letters
from velopt.documents.joined_fragments.benchmark import SUITE, borders, misread, tear


def repaired(layer, reading, **options):
    return join_fragments(layer, reading_vocabulary(reading), **options).text


def test_torn_words_are_joined_with_the_layers_own_characters():
    result = join_fragments("The in for ma tion desk.", reading_vocabulary("The informatlon desk"))
    assert result.text == "The in for ma tion desk." and result.joins == ()
    result = join_fragments("The In for ma TION. desk", reading_vocabulary("information"))
    assert result.text == "The InformaTION. desk"
    assert result.joins == ("In for ma TION.",)


@pytest.mark.parametrize("reading", ["in to into", "into in to", "In To INTO"])
def test_two_known_words_are_never_joined(reading):
    assert repaired("go in to it", reading) == "go in to it"
    assert repaired("go into it", reading) == "go into it"


def test_a_join_wins_over_pieces_that_explain_less():
    reading = "in for information"
    assert repaired("in for ma tion", reading) == "information"
    assert repaired("in for", reading) == "in for"


def test_greedy_would_fail_here():
    words = "pass password wordsmith"
    assert repaired("pass wo rd sm ith", words) == "pass wordsmith"
    # Greedy, longest from the left, would take "password" and leave "sm ith" torn.
    assert repaired("pass wo rd", words) == "password"
    assert repaired("ab cd ef gh", "abcd cdefgh") == "ab cdefgh"


def test_equal_choices_are_settled_the_same_way():
    # "abcd ef" and "ab cdef" explain as much with as many removals: the earlier piece stays apart.
    assert repaired("ab cd ef", "abcd cdef") == "ab cdef"


def valid(piece, words, short, longest):
    return (
        2 <= len(piece) <= longest
        and all(len(p) <= short for p in piece)
        and "".join(piece) in words
    )


def all_ways(pieces, words, short, longest):
    if not pieces:
        yield ()
        return
    for size in range(1, len(pieces) + 1):
        if size == 1 or valid(pieces[:size], words, short, longest):
            for rest in all_ways(pieces[size:], words, short, longest):
                yield (tuple(pieces[:size]), *rest)


def plain_reference(line, words, short, longest):
    def rank(way):
        known = sum(len("".join(p)) for p in way if "".join(p) in words)
        removed = sum(len(p) - 1 for p in way)
        return (-known, removed, [len(p) for p in way])

    best = min(all_ways(line.split(" "), words, short, longest), key=rank)
    return " ".join("".join(piece) for piece in best)


def test_the_choice_is_that_of_a_search_through_all_ways():
    draw = random.Random(11)
    for _ in range(3000):
        pieces = [
            "".join(draw.choices("ab", k=draw.randint(1, 4))) for _ in range(draw.randint(1, 9))
        ]
        words = frozenset(
            "".join(draw.choices("ab", k=draw.randint(1, 8))) for _ in range(draw.randint(0, 25))
        )
        short, longest = draw.randint(1, 4), draw.randint(2, 6)
        line = " ".join(pieces)
        result = join_fragments(line, words, short=short, longest_run=longest)
        assert result.text == plain_reference(line, words, short, longest), (line, words)


def test_only_spaces_inside_joins_ever_disappear():
    draw = random.Random(12)
    signs = [
        "a",
        "b",
        "A",
        "é",
        "e\u0301",
        "1",
        ".",
        "-",
        " ",
        " ",
        " ",
        "\u00a0",
        "\t",
        "\n",
        "\r\n",
    ]
    for _ in range(3000):
        text = "".join(draw.choices(signs, k=draw.randrange(40)))
        words = frozenset("".join(draw.choices("abé", k=draw.randint(1, 6))) for _ in range(30))
        result = join_fragments(text, words)
        kept = iter(text)
        gone = []
        for sign in result.text:
            for original in kept:
                if original == sign:
                    break
                gone.append(original)
            else:
                raise AssertionError(f"added or changed: {text!r} {result.text!r}")
        gone += kept
        assert set(gone) <= {" ", "\u00a0"}, (text, result.text)


@pytest.mark.parametrize(
    "layer",
    ["sec\ttion", "sec\ntion", "sec, tion", "sec (tion", "sec . tion", "se1 tion", "secti on"],
)
def test_where_nothing_is_joined(layer):
    words = frozenset({"section", "se1tion", "sec,tion"})
    assert join_fragments(layer, words).text == layer


def test_spaces_of_other_widths_and_punctuation_at_the_ends():
    assert repaired("(sec\u00a0 tion),", "section") == "(section),"
    assert repaired("  sec tion  \n", "section") == "  section  \n"
    assert repaired("", "section") == ""


def test_a_hyphen_at_a_line_end():
    words = "information"
    result = join_fragments("in for ma-\ntion desk", reading_vocabulary(words))
    assert result.text == "informa-\ntion desk"
    assert result.joins == ("in for ma-\ntion",)
    assert repaired("in for-\r\nma tion", words) == "infor-\r\nmation"
    # Nothing to remove on either line: the text stays as it is, and no join is reported.
    assert join_fragments("in-\nfor", frozenset({"infor"})).joins == ()
    # A hyphen inside a line, or an empty line after it, does not connect.
    assert repaired("in for ma- tion", words) == "in for ma- tion"
    assert repaired("in for ma-\n\ntion", words) == "in for ma-\n\ntion"


def test_the_vocabulary():
    reading = 'The "Infor-\n  mation" desk, DESK; well-known... 12.'
    assert reading_vocabulary(reading) == {"the", "information", "desk", "well-known", "12"}
    assert reading_vocabulary("STRASSE") == reading_vocabulary("stra\u00dfe")
    assert repaired("Caf e\u0301 s", "caf\u00e9s") == "Cafe\u0301s"


def test_coverage_reports_a_layer_that_misses_the_page():
    words = reading_vocabulary("alpha beta gamma delta of it")
    full = check_coverage("Alpha, beta: gamma delta", words)
    assert (full.share, full.found, full.of, full.enough) == (1.0, 4, 4, True)
    part = check_coverage("alpha of it", words)
    assert (part.found, part.of, part.enough) == (1, 4, False)
    assert check_coverage("", frozenset()).of == 0
    with pytest.raises(ValueError):
        check_coverage("x", words, least=2)


class Counted(frozenset):
    asked = 0

    def __contains__(self, word):
        type(self).asked += 1
        return super().__contains__(word)


@pytest.mark.parametrize("pieces", [1000, 4000])
def test_look_ups_grow_with_the_length_only(pieces):
    Counted.asked = 0
    join_fragments(" ".join(["ab"] * pieces), Counted({"abab"}), longest_run=8)
    assert Counted.asked <= pieces * 8


@pytest.mark.parametrize("options", [{"short": 0}, {"longest_run": 1}])
def test_wrong_numbers(options):
    with pytest.raises(ValueError):
        join_fragments("a b", frozenset(), **options)


def test_damaged_pages_are_mostly_repaired_and_borders_kept():
    fixed, outcome = SUITE.variants[0], SUITE.variants[2]
    pages = SUITE.datasets["small"]()
    before, after = fixed.run(pages), outcome.run(pages)
    assert SUITE.equivalent(before, after)
    observed, untouched = SUITE.observe(after), SUITE.observe(before)
    assert observed["torn_places_left"] < untouched["torn_places_left"] / 2
    assert observed["word_borders_lost"] < untouched["torn_places_left"] / 20


def test_the_damage_is_seeded_and_only_adds_spaces():
    truth = "alpha beta gamma delta " * 20
    torn = tear(truth.strip(), 0.5, 3)
    assert torn == tear(truth.strip(), 0.5, 3) != truth.strip()
    assert torn.replace(" ", "") == truth.replace(" ", "")
    assert len(misread(truth.strip(), 1.0, 3)) == len(truth.strip())
    assert borders("ab c d") == {2, 3}


def test_the_baseline_only_knows_single_letters():
    assert close_spaced_letters("a t i t l e, in for") == "atitle, in for"
    assert close_spaced_letters("in for ma tion") == "in for ma tion"
