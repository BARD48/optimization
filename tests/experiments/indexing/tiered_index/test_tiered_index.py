import random
import threading

import pytest

from experiments.indexing.tiered_index import TieredIndex, baseline, benchmark, optimized


@pytest.mark.parametrize("seed", range(4))
def test_random_operations_against_one_sorted_list(seed, monkeypatch):
    monkeypatch.setattr(optimized._Chunked, "_LONGEST", 8)
    pick = random.Random(seed)
    tiered, simple = TieredIndex(small=4, large=20), baseline.SortedIndex()
    tiers = set()
    for step in range(3000):
        # Phases of growing and of shrinking, so that all borders are passed both ways.
        name = pick.choices(["add", "remove"], [2, 1] if step // 500 % 2 == 0 else [1, 3])[0]
        entry = (pick.choice("ab"), pick.randrange(12), pick.randrange(12))
        assert getattr(tiered, name)(*entry) == getattr(simple, name)(*entry)
        low, high = pick.randrange(-1, 13), pick.randrange(-1, 13)
        assert tiered.between(entry[0], low, high) == simple.between(entry[0], low, high)
        tiers.add(tiered.tier(entry[0]))
    assert tiers >= {"scan", "sorted", "chunks"}


def fill(index, count, start=0):
    for number in range(start, count):
        assert index.add("p", number, number)


def test_the_way_down_is_not_the_way_up():
    index = TieredIndex(small=10, large=40)
    names = []
    for number in range(41):
        fill(index, number + 1, number)
        names.append(index.tier("p"))
    assert names == ["scan"] * 10 + ["sorted"] * 30 + ["chunks"]
    down = []
    for number in reversed(range(41)):
        assert index.remove("p", number, number)
        down.append((number, index.tier("p")))  # number entries are left
    assert [tier for left, tier in down if left >= 20] == ["chunks"] * 21
    assert [tier for left, tier in down if 5 <= left < 20] == ["sorted"] * 15
    assert [tier for left, tier in down if 0 < left < 5] == ["scan"] * 4
    assert down[-1] == (0, None) and index.moves == 4


def test_going_back_and_forth_at_a_border_moves_once():
    index = TieredIndex(small=10, large=40)
    fill(index, 10)
    for _ in range(50):
        assert index.add("p", 99, 99) and index.remove("p", 99, 99)
    assert index.moves == 1


def test_entries_are_a_set_and_unknown_things_are_not_there():
    index = TieredIndex(small=1, large=2)
    for size in (1, 2, 3):
        assert index.add("p", size, "x") and not index.add("p", size, "x")
        assert not index.remove("p", size, "other")
    assert index.between("p", 1, 4) == [(1, "x"), (2, "x"), (3, "x")]
    assert index.between("p", 3, 3) == [] == index.between("p", 3, 1)
    assert index.between("q", 0, 9) == [] and index.tier("q") is None
    assert not index.remove("q", 1, "x")


def test_equal_keys_across_a_split_are_all_found(monkeypatch):
    monkeypatch.setattr(optimized._Chunked, "_LONGEST", 4)
    index = TieredIndex(small=1, large=2)
    for number in range(40):
        index.add("p", 5, number)
    index.add("p", 4, 0)
    index.add("p", 6, 0)
    assert index.between("p", 5, 6) == [(5, number) for number in range(40)]
    for number in range(40):
        assert index.remove("p", 5, number)
    assert index.between("p", 0, 9) == [(4, 0), (6, 0)]


def test_readers_never_see_a_partition_with_a_gap():
    index = TieredIndex(small=8, large=32)
    for number in range(8):
        index.add("p", number, "fixed")
    fixed = [(number, "fixed") for number in range(8)]
    stop, wrong = threading.Event(), []

    def read():
        while not stop.is_set():
            if index.between("p", 0, 8) != fixed:
                wrong.append(index.tier("p"))

    readers = [threading.Thread(target=read) for _ in range(3)]
    for reader in readers:
        reader.start()
    try:
        for _ in range(20):
            for number in range(100, 140):
                index.add("p", number, "passing")
            for number in range(100, 140):
                index.remove("p", number, "passing")
    finally:
        stop.set()
        for reader in readers:
            reader.join(10)
    assert not any(reader.is_alive() for reader in readers)
    assert wrong == [] and index.moves >= 40


def test_a_key_that_cannot_be_compared_changes_nothing():
    index = TieredIndex(small=1, large=2)
    for number in range(5):
        index.add("p", number, 0)
    with pytest.raises(TypeError):
        index.add("p", "text", 0)
    assert len(index.between("p", 0, 9)) == 5


@pytest.mark.parametrize(("small", "large"), [(0, 5), (5, 5), (6, 5)])
def test_impossible_borders_are_refused(small, large):
    with pytest.raises(ValueError, match="small < large"):
        TieredIndex(small=small, large=large)


def test_both_ways_agree_on_the_benchmark_data():
    operations = benchmark.make(800)
    simple, tiered = (variant.run(operations) for variant in benchmark.SUITE.variants)
    assert simple.answers == tiered.answers and tiered.moves > 0
