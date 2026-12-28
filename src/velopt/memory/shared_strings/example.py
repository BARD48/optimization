"""Read a column with few different values, with and without a pool."""

from __future__ import annotations

import random

from velopt.memory._held import held_bytes
from velopt.memory.shared_strings import StringPool


def main() -> None:
    pick = random.Random(1)
    cells = [f"region-{pick.randrange(20)}".encode() for _ in range(20_000)]
    pool = StringPool(max_entries=1000)
    apart = [cell.decode() for cell in cells]
    shared = [pool.share(cell.decode()) for cell in cells]
    print(f"rows: {len(cells):,}, different values: {len(pool)}")
    print(f"string objects: {len(set(map(id, apart))):,} -> {len(set(map(id, shared))):,}")
    print(f"list and strings: {held_bytes(apart):,} -> {held_bytes(shared):,} bytes")
    print("equal lists:", apart == shared)


if __name__ == "__main__":
    main()
