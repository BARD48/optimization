import bz2
import lzma
import random
import zlib
from functools import partial

import pytest

from velopt.bench.data import text
from velopt.serialization.abandon_larger import Smallest, baseline, compressed, smallest

SETTINGS = [
    partial(zlib.compressobj, 9),
    partial(zlib.compressobj, 1),
    partial(zlib.compressobj, 0),
    partial(zlib.compressobj, 9, strategy=zlib.Z_HUFFMAN_ONLY),
    partial(zlib.compressobj, 9, zlib.DEFLATED, 31),
    partial(bz2.BZ2Compressor, 1),
    partial(lzma.LZMACompressor, preset=0),
    partial(lzma.LZMACompressor, format=lzma.FORMAT_ALONE, preset=1),
]


@pytest.mark.parametrize(
    "data",
    [b"", b"a", b"abc" * 30_000, text(20_000).encode(), random.Random(1).randbytes(50_000)],
    ids=["empty", "one", "repeats", "text", "noise"],
)
def test_real_compressors_give_the_answer_of_finishing_all(data):
    draw = random.Random(len(data))
    for _ in range(3):
        order = draw.sample(SETTINGS, k=4)
        ways = [compressed(new, data, block=4096) for new in order]
        assert smallest(ways) == baseline.smallest(ways)


class Encoder:
    """Yields pieces of the given lengths and notes how far it was asked."""

    def __init__(self, sizes, mark=b"x", fail_after=None):
        self.sizes, self.mark, self.fail_after = sizes, mark, fail_after
        self.taken = self.closed = self.started = 0

    def __call__(self):
        self.started += 1
        try:
            for number, size in enumerate(self.sizes):
                if number == self.fail_after:
                    raise OSError("broken")
                self.taken += 1
                yield self.mark * size
        finally:
            self.closed += 1


def test_random_piece_sizes_and_ties():
    draw = random.Random(8)
    for _ in range(1000):
        plans = [
            [draw.randrange(4) for _ in range(draw.randrange(5))]
            for _ in range(draw.randrange(1, 5))
        ]
        ways = [Encoder(plan, bytes([65 + n])) for n, plan in enumerate(plans)]
        found = smallest(ways)
        lengths = [sum(plan) for plan in plans]
        assert found.index == lengths.index(min(lengths))
        assert found == baseline.smallest(ways)


def test_an_alternative_is_dropped_when_it_reaches_the_best_length():
    first, equal, smaller, larger = (
        Encoder([5, 5]),
        Encoder([5, 5, 5]),
        Encoder([3, 3]),
        Encoder([2] * 9),
    )
    assert smallest([first, equal, smaller, larger]).index == 2
    assert [way.taken for way in (first, equal, smaller, larger)] == [2, 2, 2, 3]
    assert all(way.started == way.closed == 1 for way in (first, equal, smaller, larger))


def test_input_is_read_only_as_far_as_needed():
    data = random.Random(4).randbytes(10_000) + bytes(400_000)
    given = [0, 0]

    def source(number):
        for at in range(0, len(data), 8192):
            given[number] += len(data[at : at + 8192])
            yield data[at : at + 8192]

    ways = [
        compressed(partial(zlib.compressobj, 9), partial(source, 0)),
        compressed(partial(zlib.compressobj, 0), partial(source, 1)),  # stored: grows with input
    ]
    assert smallest(ways).index == 0
    assert given[0] == len(data)
    assert given[1] < len(data) // 10


def test_errors_are_passed_on_and_iterators_closed():
    good, bad = Encoder([50]), Encoder([1, 1], fail_after=1)
    with pytest.raises(OSError, match="broken"):
        smallest([good, bad])
    assert bad.closed == 1
    with pytest.raises(OSError):
        smallest([Encoder([1], fail_after=0)])


def test_an_abandoned_alternative_never_reaches_its_later_error():
    ways = [Encoder([2]), Encoder([2, 1], fail_after=1)]
    assert smallest(ways).index == 0
    with pytest.raises(OSError):
        baseline.smallest(ways)


def test_lists_are_alternatives_too_and_bad_arguments():
    assert smallest([lambda: [b"abc"], lambda: [b"a", b"b"]]) == Smallest(1, b"ab")
    with pytest.raises(ValueError):
        smallest([])
    with pytest.raises(ValueError):
        compressed(zlib.compressobj, b"", block=0)
