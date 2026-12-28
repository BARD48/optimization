"""Hold which document contains a word, and how often, in eight bytes a pair."""

from __future__ import annotations

import random

from velopt.memory._held import held_bytes
from velopt.memory.packed_pairs import PackedPostings
from velopt.memory.packed_pairs.baseline import TuplePostings


def main() -> None:
    pick = random.Random(1)
    pairs = [(pick.randrange(1_000_000), pick.randrange(1, 300)) for _ in range(20_000)]
    packed, tuples = PackedPostings(pairs), TuplePostings(pairs)
    print(f"tuples: {held_bytes(tuples):>9,} bytes")
    print(f"packed: {held_bytes(packed):>9,} bytes")
    print("same pairs in the same order:", list(packed) == tuples)
    key = packed[100][0]
    print("fields of one id:", packed.fields(key) == tuples.fields(key))
    try:
        PackedPostings([(1, 1), (2, 70_000)])
    except ValueError as error:
        print("refused:", error)


if __name__ == "__main__":
    main()
