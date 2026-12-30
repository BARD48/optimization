import random

import pytest

from velopt.memory._held import held_bytes
from velopt.memory.packed_pairs import PackedPostings
from velopt.memory.packed_pairs.baseline import TuplePostings


def random_pairs(seed, count=300, keys=60, fields=8):
    pick = random.Random(seed)
    return [(pick.randrange(keys), pick.randrange(fields)) for _ in range(count)]


@pytest.mark.parametrize("seed", range(6))
def test_it_answers_like_the_sorted_list_of_tuples(seed):
    pairs = random_pairs(seed)
    packed, plain = PackedPostings(pairs, field_bits=3), TuplePostings(pairs)
    assert len(set(pairs)) < len(pairs)  # duplicates are part of the test
    assert list(packed) == plain == sorted(pairs)
    assert len(packed) == len(plain)
    for key in range(-1, 62):
        assert packed.fields(key) == plain.fields(key)
        for field in range(-1, 9):
            assert ((key, field) in packed) == ((key, field) in plain)
            assert packed.count((key, field)) == plain.count((key, field))
    for cut in (slice(None), slice(3, 9), slice(-5, None), slice(None, None, -7), slice(9, 3)):
        assert packed[cut] == plain[cut]
    assert packed[0] == plain[0] and packed[-1] == plain[-1]


def test_sorted_and_unsorted_input_give_the_same():
    pairs = random_pairs(9)
    assert list(PackedPostings(sorted(pairs))) == list(PackedPostings(iter(pairs)))
    assert list(PackedPostings([(1, 5), (1, 5), (1, 4)])) == [(1, 4), (1, 5), (1, 5)]


@pytest.mark.parametrize("bits", [1, 8, 16, 32, 63])
def test_both_ends_of_the_ranges_survive(bits):
    key, field = (1 << (64 - bits)) - 1, (1 << bits) - 1
    edge = [(0, 0), (0, field), (key, 0), (key, field)]
    packed = PackedPostings(edge, field_bits=bits)
    assert list(packed) == edge
    assert packed.fields(key) == [0, field] and packed.fields(0) == [0, field]
    assert (key, field) in packed
    assert packed.fields(key + 1) == []
    for bad in ((key + 1, 0), (0, field + 1), (-1, 0), (0, -1)):
        with pytest.raises(ValueError, match="pair 1 is"):
            PackedPostings([(0, 0), bad], field_bits=bits)
        assert bad not in packed


def test_a_field_that_is_too_large_does_not_pass_for_the_next_id():
    packed = PackedPostings([(2, 0)], field_bits=4)
    assert (1, 16) not in packed and (2, 0) in packed


@pytest.mark.parametrize("stranger", [None, 5, (1,), (1, 2, 3), ("1", 2), (1.5, 2), [1, 2]])
def test_something_that_is_no_pair_is_not_in_it(stranger):
    assert stranger not in PackedPostings([(1, 2)])


def test_empty():
    packed = PackedPostings([])
    assert list(packed) == [] and len(packed) == 0 and packed.fields(3) == []
    assert (0, 0) not in packed
    with pytest.raises(IndexError):
        packed[0]


@pytest.mark.parametrize("bits", [0, 64, -1])
def test_the_room_for_the_field_is_checked(bits):
    with pytest.raises(ValueError, match="field_bits"):
        PackedPostings([], field_bits=bits)


def test_a_pair_costs_about_eight_bytes():
    pairs = [(n * 1000, n % 5000) for n in range(5000)]
    assert held_bytes(PackedPostings(pairs)) < 5000 * 10
    assert held_bytes(TuplePostings(pairs)) > 5000 * 60
