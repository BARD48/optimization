import random
from itertools import combinations

import pytest

from velopt.indexing.incremental_pairing import PairChange, PairKeeper, baseline


def share_two(a, b):
    return len(set(a) & set(b)) >= 2


def test_random_changes_keep_the_pairs_of_a_full_comparison():
    pick = random.Random(12)
    keeper, reference = PairKeeper(frozenset, share_two), baseline.AllPairs(share_two)
    items, known = {}, set()
    for _ in range(500):
        if items and pick.random() < 0.3:
            identity = pick.choice(list(items))
            del items[identity]
            change = keeper.remove(identity)
            reference.remove(identity)
        else:
            identity = pick.randrange(25)
            items[identity] = "".join(pick.choices("abcdefgh", k=pick.randrange(5)))
            change = keeper.put(identity, items[identity])
            reference.put(identity, items[identity])
        assert not change.added & known and change.retracted <= known
        known = (known | change.added) - change.retracted
        assert known == keeper.pairs() == reference.pairs()
        assert len(keeper) == len(items)
        full = {
            frozenset((a, b)) for a, b in combinations(items, 2) if share_two(items[a], items[b])
        }
        assert {frozenset(pair) for pair in known} == full
    assert keeper.full_pass() == set()
    assert keeper.compared < reference.compared


def test_only_items_with_a_common_key_are_compared():
    keeper = PairKeeper(str.split, lambda a, b: True)
    for number in range(100):
        keeper.put(number, f"word{number} other{number}")
    assert keeper.compared == 0
    assert keeper.put("x", "word7 other7 word8").added == {(7, "x"), (8, "x")}
    assert keeper.compared == 2


def test_the_full_pass_finds_what_weak_keys_miss():
    keeper = PairKeeper(lambda text: text[:1], share_two)
    for number, text in enumerate(["abc", "abd", "cab", "xyz"]):
        keeper.put(number, text)
    assert keeper.pairs() == {(0, 1)}
    assert keeper.full_pass() == {(0, 2), (1, 2)}
    assert keeper.full_pass() == set()
    assert keeper.pairs() == {(0, 1), (0, 2), (1, 2)}
    assert keeper.put(2, "zzz") == PairChange(set(), {(0, 2), (1, 2)})
    assert keeper.pairs() == {(0, 1)}


def test_replacing_an_item_keeps_its_place_in_the_pairs():
    keeper = PairKeeper(frozenset, share_two)
    keeper.put("old", "ab")
    keeper.put("new", "ab")
    assert keeper.pairs() == {("old", "new")}
    assert keeper.put("old", "abc") == PairChange(set(), set())
    assert keeper.pairs() == {("old", "new")}


def test_an_error_changes_nothing():
    def matches(a, b):
        if "!" in a + b:
            raise RuntimeError("cannot compare")
        return True

    def keys(text):
        if "?" in text:
            raise RuntimeError("no keys")
        return set(text)

    keeper = PairKeeper(keys, matches)
    keeper.put(1, "ab")
    keeper.put(2, "bc")
    for bad in ("b!", "b?"):
        with pytest.raises(RuntimeError):
            keeper.put(2, bad)
        with pytest.raises(RuntimeError):
            keeper.put(3, bad)
        assert keeper.pairs() == {(1, 2)} and len(keeper) == 2
    assert keeper.remove(2).retracted == {(1, 2)}
    with pytest.raises(KeyError):
        keeper.remove(2)


def test_nothing_is_left_behind():
    keeper = PairKeeper(frozenset, share_two)
    for number in range(20):
        keeper.put(number, "abcd")
        keeper.put(number, "cdef")
    for number in range(20):
        keeper.remove(number)
    assert len(keeper) == 0 and keeper.pairs() == set()
    assert keeper._having == {}


def test_items_without_keys_match_nobody_until_the_full_pass():
    keeper = PairKeeper(lambda item: [], lambda a, b: True)
    assert keeper.put(1, "a") == PairChange() == keeper.put(2, "b")
    assert keeper.full_pass() == {(1, 2)}
