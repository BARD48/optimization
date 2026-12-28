import math
import random

import pytest

from experiments.caching.match_new_items import RankingCache, baseline, benchmark


class Collection:
    """Items are words with counts. The search looks at all of them."""

    def __init__(self, k, rare_words_count_more=False):
        self.k, self.items, self.rare = k, {}, rare_words_count_more

    def search(self, words):
        found = []
        for number, item in self.items.items():
            shared = [word for word in words if word in item]
            if shared:
                found.append((number, sum(item[word] * self.weight(word) for word in shared)))
        return sorted(found, key=lambda hit: (-hit[1], hit[0]))[: self.k]

    def weight(self, word):
        if not self.rare:
            return 1
        return math.log(1 + len(self.items) / sum(word in item for item in self.items.values()))

    def score(self, words, item):
        """The score of one item, as it is at this moment."""
        shared = [word for word in words if word in item]
        return sum(item[word] * self.weight(word) for word in shared) if shared else None


def wrong_answers(rare_words_count_more, seeds):
    """How many answers of the cache differ from a new search, over random changes."""
    wrong = kept = 0
    for seed in range(seeds):
        pick = random.Random(seed)
        collection = Collection(3, rare_words_count_more)
        cache = RankingCache(collection.score, 3)
        queries = [("a", "b"), ("b", "c"), ("d",), ("a", "d", "e")]
        for number in range(80):
            item = {word: pick.randint(1, 4) for word in pick.sample("abcde", pick.randint(1, 3))}
            identity = pick.choice([number, -number])
            collection.items[identity] = item
            kept += len(cache) - len(cache.added(identity, item))
            if pick.random() < 0.3:
                gone = pick.choice(list(collection.items))
                del collection.items[gone]
                cache.removed(gone)
            for query in queries:
                wrong += cache.get(query, collection.search) != collection.search(query)
    assert kept > 0
    return wrong


def test_no_ranking_is_missed_if_the_score_depends_on_the_item_alone():
    assert wrong_answers(rare_words_count_more=False, seeds=12) == 0


def test_rankings_are_missed_if_the_score_depends_on_the_collection():
    """The outcome of the experiment: it cannot be the only check then."""
    assert wrong_answers(rare_words_count_more=True, seeds=5) > 0


def ranked(*hits):
    return lambda query: list(hits)


@pytest.mark.parametrize(
    ("identity", "score", "enters"),
    [
        (9, 6.0, True),
        (9, 5.0, False),  # equal to the last place, and a higher number
        (1, 5.0, True),  # equal, and a lower number
        (9, 4.9, False),
        (1, None, False),
        (9, math.inf, True),
        (9, math.nan, True),  # in doubt, search again
    ],
)
def test_the_border_is_the_last_place(identity, score, enters):
    cache = RankingCache(lambda query, item: item, 2)
    cache.get("q", ranked((3, 8.0), (4, 5.0)))
    assert cache.added(identity, score) == (["q"] if enters else [])
    assert len(cache) == (0 if enters else 1)


def test_a_ranking_with_a_free_place_takes_anything_that_matches():
    cache = RankingCache(lambda query, item: item, 3)
    cache.get("short", ranked((3, 8.0)))
    cache.get("empty", ranked())
    assert cache.added(9, None) == []
    assert cache.added(9, -100.0) == ["short", "empty"]


def test_a_removed_item_drops_only_the_rankings_it_is_in():
    cache = RankingCache(lambda query, item: None, 2)
    cache.get("p", ranked((1, 2.0), (2, 1.0)))
    cache.get("q", ranked((2, 2.0), (3, 1.0)))
    assert cache.removed(1) == ["p"] and cache.removed(1) == [] and len(cache) == 1


@pytest.mark.parametrize("change", ["added", "removed"])
def test_a_change_during_the_search_keeps_its_result_out(change):
    cache = RankingCache(lambda query, item: None, 2)

    def search(query):
        cache.added(7, "x") if change == "added" else cache.removed(7)
        return [(1, 1.0)]

    assert cache.get("q", search) == [(1, 1.0)] and len(cache) == 0


def test_the_bound_and_a_copy_for_each_caller():
    cache = RankingCache(lambda query, item: item, 2, max_queries=2)
    for query in ("p", "q", "p", "r"):
        cache.get(query, ranked((1, 1.0))).clear()
    assert len(cache) == 2
    assert cache.get("p", ranked()) == [(1, 1.0)] and cache.get("q", ranked()) == []


def test_errors_and_impossible_settings():
    def broken(query):
        raise OSError("search is down")

    cache = RankingCache(lambda query, item: item, 2)
    with pytest.raises(OSError, match="down"):
        cache.get("q", broken)
    assert len(cache) == 0
    for options in ({"k": 0}, {"k": 1, "max_queries": 0}):
        with pytest.raises(ValueError, match="at least 1"):
            RankingCache(lambda query, item: None, **options)


def test_fewer_searches_and_the_same_answers():
    work = benchmark.make(150, 200)
    everything, some = (variant.run(work) for variant in benchmark.SUITE.variants)
    assert everything.answers == some.answers and some.searches < everything.searches
    cache = baseline.DropAll(benchmark.score, 1)
    cache.get("q", ranked())
    assert cache.removed(1) == ["q"]
