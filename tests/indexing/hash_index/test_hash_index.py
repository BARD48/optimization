import random
from operator import itemgetter

import pytest

from velopt.indexing.hash_index import RecordIndex, UnhashableKey, baseline

KEY = itemgetter(0)


def make(count, seed, keys=20):
    pick = random.Random(seed)
    return [(pick.randrange(keys), pick.randrange(5)) for _ in range(count)]


@pytest.mark.parametrize("count", [0, 1, 2, 300])
def test_it_finds_what_a_scan_finds(count):
    rows = make(count, count)
    index = RecordIndex(rows, KEY)
    assert len(index) == count and list(index) == rows
    for key in range(-1, 22):
        assert index.find(key) == baseline.find(rows, KEY, key)
        assert [rows[p] for p in index.positions(key)] == index.find(key)


def test_equal_records_are_all_returned():
    twin = {"k": 1}
    index = RecordIndex([twin, {"k": 1}, twin], itemgetter("k"))
    found = index.find(1)
    assert len(found) == 3 and found[0] is twin and found[2] is twin


def test_it_stays_right_through_random_changes():
    pick = random.Random(4)
    model = dict(enumerate(make(50, 9)))
    index = RecordIndex(model.values(), KEY)
    for _ in range(600):
        if model and pick.random() < 0.5:
            position = pick.choice(list(model))
            assert index.remove(position) == model.pop(position)
        else:
            row = (pick.randrange(8), pick.random())
            position = index.add(row)
            assert position not in model
            model[position] = row
        rows = list(model.values())
        wanted = pick.choices(range(10), k=3)
        assert index.find(wanted[0]) == baseline.find(rows, KEY, wanted[0])
        assert index.find_any(wanted) == baseline.find_any(rows, KEY, wanted)
    assert len(index) == len(model)


def test_several_keys_give_each_record_once_and_in_order():
    rows = make(200, 1, keys=6)
    index = RecordIndex(rows, KEY)
    assert index.find_any([5, 1, 5, 99, 1]) == baseline.find_any(rows, KEY, [5, 1, 99])
    assert index.find_any(iter([3])) == index.find(3)
    assert index.find_any([]) == []


def test_only_the_wanted_records_are_touched():
    reads = []

    def key(row):
        reads.append(row)
        return row[0]

    rows = make(500, 2, keys=100)
    index = RecordIndex(rows, key)
    assert len(reads) == 500
    index.find(3)
    index.find_any([4, 5])
    index.remove(0)
    assert len(reads) == 500


def test_a_changed_record_can_still_be_removed():
    row = {"k": "old"}
    index = RecordIndex([row], itemgetter("k"))
    row["k"] = "new"
    assert index.remove(0) is row
    assert index.find("old") == [] and len(index) == 0


def test_none_is_a_key_like_any_other():
    index = RecordIndex([(None, 1), (0, 2)], KEY)
    assert index.find(None) == [(None, 1)]
    assert index.find(0) == [(0, 2)]


def test_a_key_that_cannot_be_hashed_is_refused_and_changes_nothing():
    index = RecordIndex([("a", 1)], KEY)
    with pytest.raises(UnhashableKey, match="list"):
        index.add((["a"], 2))
    with pytest.raises(UnhashableKey):
        index.find(["a"])
    with pytest.raises(UnhashableKey):
        index.positions(("a", []))
    with pytest.raises(UnhashableKey):
        index.find_any(["a", {}])
    with pytest.raises(UnhashableKey):
        RecordIndex([([], 1)], KEY)
    assert len(index) == 1 and index.find("a") == [("a", 1)]
    assert index.add(("a", 3)) == 1


def test_a_position_is_removed_once_and_never_reused():
    index = RecordIndex([("a", 1), ("a", 2)], KEY)
    index.remove(1)
    with pytest.raises(KeyError):
        index.remove(1)
    with pytest.raises(KeyError):
        index.remove(-1)
    assert index.add(("a", 3)) == 2
