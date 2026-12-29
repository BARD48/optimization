import random
import unicodedata

import pytest

from velopt.indexing.corpus_spelling import (
    SpellingMap,
    benchmark,
    fold_letters,
    restore_from_sample,
)
from velopt.indexing.corpus_spelling.baseline import restore_by_scanning


def mapped(*texts, scope="s", **options):
    spellings = SpellingMap(**options)
    for number, text in enumerate(texts):
        spellings.add((scope, number), text, scope=scope)
    return spellings


def test_the_map_equals_scanning_while_documents_come_and_go():
    pick = random.Random(11)
    pool = benchmark.make_words(25, seed=2)
    pool += [fold_letters(word) for word in pool[:10]]
    spellings, documents = SpellingMap(), {}
    restored = 0
    for _ in range(600):
        key = pick.randrange(30)
        if pick.random() < 0.3:
            documents.pop(key, None)
            spellings.remove(key)
        else:
            scope, text = pick.choice("abc"), " ".join(pick.choices(pool, k=pick.randrange(6)))
            documents[key] = (scope, text)
            spellings.add(key, text, scope=scope)
        query = fold_letters(" ".join(pick.choices(pool, k=3)))
        scopes = pick.sample("abcd", pick.randrange(4))
        options = {"min_count": pick.choice([1, 2]), "min_share": pick.choice([0.6, 1.0])}
        expected = restore_by_scanning(query, documents, scopes=scopes, **options)
        assert spellings.restore(query, scopes=scopes, **options) == expected
        restored += len(expected.changed)
    assert restored > 50 and len(spellings) == len(documents)
    for key in list(documents):
        spellings.remove(key)
    assert spellings.entries == 0 and len(spellings) == 0


def test_a_word_of_a_scope_the_caller_cannot_read_does_not_show():
    spellings = mapped("zørvan", "zørvan", scope="private")
    spellings.add("open", "plain text", scope="public")
    hidden = spellings.restore("zorvan", scopes=["public"])
    assert hidden.spelled == "zorvan" and hidden.changed == ()
    assert hidden == spellings.restore("zorvan", scopes=["no such scope"])
    assert spellings.restore("zorvan", scopes=["private"]).spelled == "zørvan"


def test_a_scope_named_twice_counts_once():
    spellings = mapped("mölu")
    assert spellings.restore("molu", scopes=["s", "s"]).spelled == "molu"


@pytest.mark.parametrize(
    ("special", "plain", "expected"),
    [
        (3, 0, "tåsk"),
        (1, 0, "task"),
        (4, 1, "tåsk"),
        (3, 1, "task"),
        (2, 2, "task"),
        (1, 9, "task"),
    ],
)
def test_the_best_spelling_needs_evidence_and_a_clear_win(special, plain, expected):
    spellings = mapped(*["tåsk"] * special, *["task"] * plain)
    assert spellings.restore("task", scopes=["s"]).spelled == expected


def test_a_text_that_repeats_a_word_counts_once():
    spellings = mapped("mölu " * 50)
    assert spellings.restore("molu", scopes=["s"]).spelled == "molu"


def test_a_query_with_special_letters_is_left_alone():
    spellings = mapped("mölu tåsk", "mölu tåsk")
    for query in ("mölu task", "molu tåsk", unicodedata.normalize("NFD", "mölu task")):
        found = spellings.restore(query, scopes=["s"])
        assert found.spelled == query and found.changed == ()
        assert found.folded == "molu task"


def test_case_punctuation_and_unknown_words_are_kept():
    spellings = mapped("mölu tåsk", "mölu tåsk")
    found = spellings.restore("MOLU, Task; (xyz) mOlU?", scopes=["s"])
    assert found.spelled == "MÖLU, Tåsk; (xyz) mÖlU?"
    assert found.changed == (("MOLU", "MÖLU"), ("Task", "Tåsk"), ("mOlU", "mÖlU"))
    assert found.folded == "molu, task; (xyz) molu?"
    assert spellings.restore("...", scopes=["s"]).spelled == "..."
    assert spellings.restore("", scopes=["s"]).spelled == ""


def test_letters_that_decomposition_does_not_split():
    assert fold_letters("ıİøØłŁđħŧæœßẞþð") == "iioolldhtaeoessssthd"
    spellings = mapped("straße kırmızı łąka", "straße kırmızı łąka")
    found = spellings.restore("Strasse KIRMIZI laka", scopes=["s"])
    assert found.spelled == "Straße KIRMIZI łąka"
    assert found.changed == (("Strasse", "Straße"), ("laka", "łąka"))


def test_marks_of_other_scripts_are_not_removed():
    assert fold_letters("\u0915\u093f") == "\u0915\u093f"  # a consonant and its vowel sign
    assert fold_letters("e\u0301") == "e"


def test_a_language_with_its_own_case_rules():
    def lower(word):
        return word.replace("I", "ı").replace("İ", "i").lower()

    def upper(word):
        return word.replace("i", "İ").upper()

    spellings = mapped("IŞIK", "ışık", lower=lower, upper=upper)
    assert spellings.restore("Isik", scopes=["s"]).spelled == "Işık"
    assert spellings.restore("isik", scopes=["s"]).spelled == "ışık"


def test_the_sample_is_bounded():
    taken = []

    def hits():
        for number in range(1000):
            taken.append(number)
            yield "mölu"

    assert restore_from_sample("molu", hits(), max_texts=3).spelled == "mölu"
    assert len(taken) <= 4
    assert restore_from_sample("molu", ["mölu"] * 9, max_texts=0).spelled == "molu"


@pytest.mark.parametrize(
    "options", [{"min_count": 0}, {"min_share": 0.5}, {"min_share": 1.1}, {"max_texts": -1}]
)
def test_impossible_limits_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        restore_from_sample("a", [], **options)


def test_the_benchmark_variants_agree():
    data = benchmark.SUITE.datasets["medium"]()
    scanned, mapped_ = (variant.run(data) for variant in benchmark.SUITE.variants)
    assert scanned == mapped_ and any(one.changed for one in scanned)
