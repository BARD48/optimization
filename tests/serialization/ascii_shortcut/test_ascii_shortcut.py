import random
import unicodedata

import pytest

from velopt.serialization.ascii_shortcut import baseline, casefold_text, optimized, search_text

PAIRS = [(casefold_text, baseline.casefold_text), (search_text, baseline.search_text)]


@pytest.mark.parametrize("part", range(8))
def test_every_code_point_alone(part):
    # Planes 3 to 16 are empty, private or uniform: there, a sample is enough.
    codes = [*range(0x30000), *range(0x30000, 0x110000, 251)][part::8]
    for function, usual in PAIRS:
        for code in codes:
            letter = chr(code)
            if function(letter) != usual(letter):
                raise AssertionError(f"{function.__name__} differs on U+{code:04X}")


def test_all_pairs_of_ascii_characters():
    texts = [chr(a) + chr(b) for a in range(128) for b in range(128)]
    for function, usual in PAIRS:
        assert [function(text) for text in texts] == [usual(text) for text in texts]


def test_random_text():
    pick = random.Random(1)
    letters = "aZ 9\u0301\u0327éÇßİıŁﬁΣς\u1e9b\u0323漢한\u1100\u1161\U0001f600\ud800"
    for _ in range(3000):
        text = "".join(pick.choices(letters, k=pick.randrange(9)))
        for function, usual in PAIRS:
            assert function(text) == usual(text)


def test_ascii_text_does_not_reach_the_unicode_tables(monkeypatch):
    def not_needed(form, text):
        raise AssertionError(f"{form} asked for {text!r}")

    fake = type("Tables", (), {"normalize": staticmethod(not_needed)})
    monkeypatch.setattr(optimized, "unicodedata", fake)
    text = "".join(map(chr, range(128)))
    assert casefold_text(text) == search_text(text) == text.lower()
    assert casefold_text("") == search_text("") == ""
    with pytest.raises(AssertionError):
        casefold_text("é")


def test_spellings_that_belong_together():
    assert casefold_text("STRASSE") == casefold_text("Straße") == "strasse"
    assert casefold_text("E\u0301") == casefold_text("\u00c9") == "\u00e9"
    assert casefold_text("ﬁ") == "fi" and casefold_text("ΣΑΣ") == casefold_text("σας")
    assert search_text("Crème BRÛLÉE") == "creme brulee"
    assert search_text("\u1ec6") == "e" and search_text("ıøł") == "ıøł"


def test_the_table_of_marks_agrees_with_the_standard():
    for code in range(0x250, 0x3000):
        expected = None if unicodedata.combining(chr(code)) else code
        assert optimized._NO_MARKS[code] == expected
