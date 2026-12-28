import random

import pytest

from velopt.indexing.partitioned_search import PartitionedIndex, baseline

CALLERS = ["ann", "bob", "cem", "nobody"]


def random_item(pick):
    readers = None
    if pick.random() < 0.4:
        readers = pick.sample(CALLERS[:3], pick.randrange(4))
    return pick.choices("abcdef", k=pick.randrange(7)), readers


def test_every_caller_gets_the_filtered_full_ranking_through_all_changes():
    pick = random.Random(15)
    index, reference = PartitionedIndex(), baseline.FilteredRanking()
    for _ in range(400):
        identity = pick.randrange(30)
        if pick.random() < 0.2:
            assert index.remove(identity) == reference.remove(identity)
        else:
            words, readers = random_item(pick)
            index.put(identity, words, readers)
            reference.put(identity, words, readers)
        query = pick.choices("abcdefgh", k=pick.randrange(5))
        k = pick.choice([0, 1, 3, 50])
        for caller in CALLERS:
            assert index.search(query, k, caller).hits == reference.search(query, k, caller)


def test_the_filtered_ranking_is_what_its_name_says():
    pick = random.Random(16)
    reference = baseline.FilteredRanking()
    readers = {}
    for identity in range(40):
        words, readers[identity] = random_item(pick)
        reference.put(identity, words, readers[identity])
    ranking = reference.ranking("abc")
    assert ranking == sorted(ranking, key=lambda hit: (-hit[1], hit[0]))
    for caller in CALLERS:
        visible = [hit for hit in ranking if readers[hit[0]] is None or caller in readers[hit[0]]]
        assert reference.search("abc", 100, caller) == visible


def test_hidden_items_change_nothing_a_caller_can_see():
    pick = random.Random(17)
    index = PartitionedIndex()
    for identity in range(20):
        index.put(identity, pick.choices("abcd", k=5))
    index.put(20, "aab", ["ann"])
    before = index.search("abcd", 30, "bob"), index.search("abcd", 30, "ann")
    for identity in range(100, 160):
        index.put(identity, pick.choices("abcdxyz", k=9), ["cem"])
    index.put(200, "abcd", [])
    assert (index.search("abcd", 30, "bob"), index.search("abcd", 30, "ann")) == before


def test_an_item_moves_between_the_parts_and_keeps_its_score():
    index = PartitionedIndex()
    index.put(1, "ab")
    index.put(2, "ab", ["ann"])
    index.put(3, "ab", ["bob"])
    hits = index.search("ab", 9, "ann").hits
    assert [identity for identity, _ in hits] == [1, 2] and hits[0][1] == hits[1][1]
    index.put(2, "ab")
    assert [identity for identity, _ in index.search("ab", 9, "nobody").hits] == [1, 2]
    index.put(2, "ab", ["bob"])
    assert [identity for identity, _ in index.search("ab", 9, "ann").hits] == [1]
    assert index.search("ab", 9, "bob").compared == 2
    assert len(index) == 3
    assert index.remove(2) and not index.remove(2)


def test_only_items_of_the_caller_are_compared():
    index = PartitionedIndex()
    for identity in range(50):
        index.put(identity, "a", ["ann" if identity % 10 == 0 else "bob"])
    found = index.search("a", 3, "ann")
    assert [identity for identity, _ in found.hits] == [0, 10, 20] and found.compared == 5


def test_nothing_to_find_and_wrong_arguments():
    index = PartitionedIndex()
    assert index.search("a", 5, "ann").hits == []
    index.put(1, "")
    index.put(2, "b", ["ann"])
    assert index.search("a", 5, "ann").hits == [] == index.search([], 5, "ann").hits
    assert index.search("b", 5, "ann").hits[0][1] > 0
    with pytest.raises(ValueError, match="negative"):
        index.search("a", -1, "ann")
    with pytest.raises(TypeError, match="one string"):
        index.put(1, "a", "ann")
