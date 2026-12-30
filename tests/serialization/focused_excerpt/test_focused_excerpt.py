import random
import unicodedata

import pytest

from velopt.bench.data import text as make_text
from velopt.serialization.focused_excerpt import baseline, benchmark, excerpt


def rebuilt(text, found, mark):
    """The excerpt as its spans describe it."""
    parts = mark.join(text[start:end] for start, end in found.spans)
    if text[: found.spans[0][0]].strip():
        parts = mark.lstrip() + parts
    if text[found.spans[-1][1] :].strip():
        parts += mark.rstrip()
    return parts


def test_random_texts_and_limits():
    pick = random.Random(1)
    whole = [make_text(120, seed=seed) for seed in range(5)]
    for _ in range(300):
        text = pick.choice(whole)[pick.randrange(300) :][: pick.randrange(10, 900)]
        words = pick.sample(text.replace(".", "").split(), k=min(3, len(text.split())))
        mark = pick.choice([" ... ", " … ", "|"])
        budget = pick.randrange(2 * len(mark) + 1, 200)
        found = excerpt(text, words, budget, windows=pick.randint(1, 4), mark=mark)
        assert len(found.text) <= budget and found.matched
        assert found.text == rebuilt(text, found, mark)
        ends = [at for span in found.spans for at in span]
        assert ends == sorted(ends) and len(set(ends)) == len(ends)
        assert ends[0] >= 0 and ends[-1] <= len(text)
        if budget > 2 * len(mark) + 4 * 25:  # room for the longest word in each of the windows
            for start, end in found.spans:
                assert start == 0 or not (text[start - 1].isalnum() and text[start].isalnum())
                assert end == len(text) or not (text[end - 1].isalnum() and text[end].isalnum())
            shown = found.text.casefold()
            assert any(word.casefold() in shown for word in words)


FILLER = "nothing of interest here " * 12


def test_the_place_is_shown_and_named():
    text = FILLER + "the pump needs oil " + FILLER
    found = excerpt(text, "Pump", 60)
    assert "the pump needs oil" in found.text
    assert found.text.startswith("... ") and found.text.endswith(" ...")
    ((start, end),) = found.spans
    assert found.text == f"... {text[start:end]} ..."


def test_two_places_share_the_room():
    text = FILLER + "red apple " + FILLER + "green pear " + FILLER
    found = excerpt(text, ["apple", "pear"], 100)
    assert len(found.spans) == 2 and "red apple" in found.text and "green pear" in found.text
    assert found.text.count(" ... ") == 1
    one = excerpt(text, ["apple", "pear"], 100, windows=1)
    assert len(one.spans) == 1 and len(one.text) > 80


def test_different_words_come_before_repeats():
    text = "apple " * 5 + FILLER + "apple apple pear " + FILLER + "apple fig " + FILLER
    found = excerpt(text, ["apple", "pear", "fig"], 90, windows=2)
    assert "pear" in found.text and "fig" in found.text


def test_windows_that_touch_become_one():
    text = FILLER + "alpha one two three beta one two three gamma " + FILLER
    found = excerpt(text, ["alpha", "beta", "gamma"], 95)
    assert len(found.spans) == 1 and "alpha one two three beta one two three gamma" in found.text


def test_a_text_that_fits_is_returned_whole():
    assert excerpt("short text", "text", 11).text == "short text"
    assert excerpt("short text", "text", 11).spans == ((0, 10),)
    assert excerpt("0123456789a", "x", 11).text == "0123456789a"
    empty = excerpt("", "x", 11)
    assert (empty.text, empty.spans, empty.matched) == ("", (), False)


@pytest.mark.parametrize("words", ["zebra", "", [], [" ", ""]])
def test_without_a_match_it_is_the_beginning(words):
    found = excerpt(FILLER, words, 41)
    assert not found.matched and found.spans == ((0, 35),)
    assert found.text == "nothing of interest here nothing of ..."
    assert excerpt("x" * 50, "zebra", 20).text == "x" * 16 + " ..."  # one word that has no gap


@pytest.mark.parametrize(
    ("word", "written"),
    [
        ("resume", "Résumés"),
        ("RÉSUMÉ", "resume"),
        ("resume", unicodedata.normalize("NFD", "Résumé")),
        ("strasse", "Straße"),
        ("straße", "STRASSE"),
        ("istanbul", "İstanbul"),
        ("office", "o\ufb03ce"),  # one letter for three
        ("öl", "Ölfilter"),
    ],
)
def test_offsets_are_right_where_folding_changes_the_length(word, written):
    before = "ßßß ﬃ İİ é̀ " * 20
    text = before + f"see {written} now. " + "ß ﬁ " * 60
    found = excerpt(text, word, 60, windows=1)
    assert found.matched and f"see {written} now." in found.text
    ((start, end),) = found.spans
    assert text[start:end] in found.text and start < len(before) + 4 < end


def test_too_many_windows_for_the_room_become_fewer():
    text = "aa " * 40 + "lighthouse " + "bb " * 40 + "waterfall " + "cc " * 40
    for budget in range(21, 80):
        found = excerpt(text, ["lighthouse", "waterfall"], budget, windows=5)
        assert "lighthouse" in found.text or "waterfall" in found.text
        assert len(found.spans) == (2 if budget >= 2 * 10 + 3 * 5 else 1)


def test_an_accent_is_not_separated_from_its_letter():
    text = "e\u0301" * 200
    for budget in range(12, 40):
        for word in ("z", "e"):
            found = excerpt(text, word, budget)
            assert len(found.text) <= budget
            shown = found.text.replace(" ... ", "").replace("... ", "").replace(" ...", "")
            assert shown and shown == "e\u0301" * (len(shown) // 2)
    text = "aa " * 40 + "cafe\u0301 " * 40
    for budget in range(20, 60):
        shown = excerpt(text, "cafe", budget).text
        assert shown.count("cafe") == shown.count("cafe\u0301")


def test_words_match_at_their_beginning_only():
    text = "unfiltered " * 20 + "filters " + "unfiltered " * 20
    ((start, end),) = excerpt(text, "filter", 40).spans
    assert start <= text.index(" filters") + 1 < end
    assert not excerpt("unfiltered " * 20, "filter", 40).matched


def test_signs_in_words_are_taken_as_they_are():
    text = FILLER + "version (2.0) " + FILLER
    assert "(2.0)" in excerpt(text, ["(2.0)"], 60).text
    assert not excerpt(text, ["2x0"], 60).matched
    assert "version (2.0)" in excerpt(text, ["version (2"], 60).text


def test_a_word_that_is_too_long_is_cut():
    text = "a " * 50 + "w" * 500 + " b" * 50
    found = excerpt(text, "www", 40)
    assert found.matched and len(found.text) <= 40 and "w" * 30 in found.text


def test_white_space_alone_is_no_gap():
    text = "  \n" + "pump " + "word " * 40
    assert not excerpt(text, "pump", 40).text.startswith("...")


@pytest.mark.parametrize(
    ("budget", "options"), [(10, {}), (30, {"windows": 0}), (2, {"mark": "|"})]
)
def test_impossible_limits_are_refused(budget, options):
    with pytest.raises(ValueError, match=r"budget|windows"):
        excerpt("a text", "text", budget, **options)


def test_the_words_are_seen_in_the_benchmark():
    cases = benchmark.make(6, 300)
    beginning, focused = (variant.run(cases) for variant in benchmark.SUITE.variants)
    assert benchmark.honest(beginning) and benchmark.honest(focused)
    seen = [benchmark.SUITE.observe(one)["wanted_words_seen"] for one in (beginning, focused)]
    assert seen[1] == 1.0 > seen[0]
    assert baseline.head("abc", "x", 11).text == "abc"
