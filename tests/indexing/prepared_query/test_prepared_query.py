import random
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.indexing.prepared_query import Prepared, baseline, optimized, prepare_item, score_all

HARD = [
    "",
    " ",
    "?!",
    "a",
    "a a a",
    "a b a",
    "ab a b",
    "b x y a",
    "a x b",
    "a x y b",
    "a x y z b",
    "2024",
    "2024 a 2024",
    "20 2024",
    "Straße STRASSE strasse",
    "ﬁne fine Fine",
    "é e\u0301 É",
    "a.b*c (d) [e]",
    "under_score under",
    "\u0663 3 ٣",
    "² 2",
    "İstanbul istanbul",
]


@pytest.mark.parametrize("query", HARD)
def test_hard_texts_score_as_in_the_plain_function(query):
    assert score_all(query, HARD) == baseline.score_all(query, HARD)


def test_random_texts_score_as_in_the_plain_function():
    pick = random.Random(7)
    pool = ["ab", "abc", "Abcd", "b", "BC", "c", "12", "123", "x-y", "é", "c."]
    for _ in range(300):
        query = " ".join(pick.choices(pool, k=pick.randint(0, 4)))
        items = [" ".join(pick.choices(pool, k=pick.randint(0, 9))) for _ in range(5)]
        assert score_all(query, items) == baseline.score_all(query, items)


def test_each_field_means_what_it_says():
    score = score_all("red apple 7", ["Red, sweet apples and apple no. 7"])[0]
    assert (score.near, score.words, score.beginnings, score.numbers) == (False, 2, 0, 1)
    assert score_all("app", ["apples"])[0].beginnings == 1
    assert score_all("1", ["12"])[0].total == 0
    assert score_all("a b", ["a x y b"])[0].near
    assert not score_all("a b", ["a x y z b"])[0].near
    assert not score_all("a b", ["b a"])[0].near


def test_the_query_is_folded_once_and_kept_items_never_again(monkeypatch):
    folded = []
    fold = optimized._fold
    monkeypatch.setattr(optimized, "_fold", lambda text: folded.append(text) or fold(text))
    texts = [f"text {number}" for number in range(50)]
    expected = score_all("Query 7", texts)
    assert folded.count("Query 7") == 1 and len(folded) == 51

    items = [prepare_item(text) for text in texts]
    query = Prepared("Query 7")
    folded.clear()
    assert score_all(query, items) == expected
    assert folded == []


def test_plain_and_prepared_items_may_be_mixed_and_streamed():
    texts = ["one two", "two three"]
    expected = baseline.score_all("two", texts)
    assert score_all("two", iter([texts[0], prepare_item(texts[1])])) == expected
    assert score_all("two", []) == []


def test_threads_share_a_prepared_query():
    query = Prepared("ab 12")
    items = [prepare_item(f"ab {n} 12") for n in range(200)]
    expected = [query.score(item) for item in items]
    with ThreadPoolExecutor(4) as pool:
        for result in pool.map(lambda _: score_all(query, items), range(8), timeout=10):
            assert result == expected
