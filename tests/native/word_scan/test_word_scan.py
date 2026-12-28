import random
import threading

import pytest

from velopt.bench.data import text as make_text
from velopt.native.word_scan import WordScanner, baseline, optimized


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def same(words, text, **options):
    found = WordScanner(words, **options).find(text)
    assert found == baseline.WordScanner(words, **options).find(text)
    return found


def test_whole_words_with_their_places_and_numbers():
    text = "a party of art, ART and art_1; art"
    assert same(["art", "of"], text) == [(8, 10, 1), (11, 14, 0), (31, 34, 0)]
    assert same(["art", "of"], text, ignore_case=True) == [
        (8, 10, 1),
        (11, 14, 0),
        (16, 19, 0),
        (31, 34, 0),
    ]
    assert same(["ART"], "Art aRT", ignore_case=True) == [(0, 3, 0), (4, 7, 0)]


def test_every_character_next_to_a_word():
    for code in [*range(0x180), 0x2028, 0x3042, 0xD800, 0x1F600]:
        for text in (f"{chr(code)}ab", f"ab{chr(code)}", f"ab{chr(code)}ab ab"):
            same(["ab", "b"], text)
            same(["ab", "b"], text, ignore_case=True)


@pytest.mark.parametrize("ignore_case", [False, True])
@pytest.mark.parametrize("letters", ["abAB_9 .-\n", "abAB_9 .-\né\u0307ßẞİıçÇ"])
def test_random_texts(letters, ignore_case):
    pick = random.Random(len(letters))
    known = {"".join(pick.choices("abAB_9éçÇİ", k=pick.randrange(1, 4))) for _ in range(60)}
    words, seen = [], set()
    for word in sorted(known):
        folded = baseline.WordScanner._lower_ascii(word) if ignore_case else word
        if folded not in seen:
            seen.add(folded)
            words.append(word)
    finds = 0
    for _ in range(300):
        text = "".join(pick.choices(letters, k=pick.randrange(40)))
        finds += len(same(words, text, ignore_case=ignore_case))
    assert finds > 100


def test_many_words_in_a_long_text():
    text = make_text(20_000)
    for searched in (text, text.encode("ascii", "ignore").decode()):
        all_words = searched.replace(".", " ").split()
        words = sorted(set(all_words))
        assert len(same(words, searched)) == len(all_words)
        same(words[::3], searched)


def test_nothing_to_find():
    assert same([], "some text") == []
    assert same(["word"], "") == []
    assert same(["word"], " \0\t..") == []
    assert same(["é"], "plain e") == []


def test_numbers_count_words_that_no_ascii_text_holds():
    assert same(["é", "b", "ü", "a"], "a b") == [(0, 1, 3), (2, 3, 1)]
    assert same(["é", "b", "ü", "a"], "ü b") == [(0, 1, 2), (2, 3, 1)]


@pytest.mark.parametrize("wrong", ["", "two words", "well-known", "a.", " a", "a\n", "\ud800"])
def test_entries_that_are_not_one_word(wrong):
    with pytest.raises(ValueError, match=r"words\[1\] is not one word"):
        WordScanner(["a", wrong])


def test_repeated_and_wrong_entries():
    with pytest.raises(ValueError, match=r"words\[2\] repeats words\[0\]"):
        WordScanner(["a", "b", "a"])
    with pytest.raises(ValueError, match="repeats"):
        WordScanner(["a", "A"], ignore_case=True)
    assert WordScanner(["a", "A"]).find("A a") == [(0, 1, 1), (2, 3, 0)]
    with pytest.raises(TypeError):
        WordScanner(["a", 5])
    with pytest.raises((TypeError, AttributeError)):
        WordScanner(["a"]).find(b"a")


def test_threads_share_one_scanner():
    text = make_text(3000).encode("ascii", "ignore").decode()
    scanner = WordScanner(sorted(set(text.replace(".", " ").split()))[::2])
    expected = scanner.find(text)
    results = [None] * 6
    barrier = threading.Barrier(6, timeout=10)

    def work(place):
        barrier.wait()
        results[place] = [scanner.find(text) for _ in range(5)]

    threads = [threading.Thread(target=work, args=(n,), daemon=True) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert results == [[expected] * 5] * 6


def test_the_extension_answers_ascii_text_and_declines_the_rest(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    scanner = optimized._native.word_scanner(["é", "b"], False)
    assert scanner.find("a b") == [(2, 3, 1)]
    assert scanner.find("é b") is None
    assert optimized._native.word_scanner(["a b"], False) is None
    ready = WordScanner(["b"])
    monkeypatch.setattr(optimized, "_WORD", None)
    assert ready.find("a b") == [(2, 3, 0)]
