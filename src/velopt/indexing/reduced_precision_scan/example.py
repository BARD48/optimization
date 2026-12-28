"""How much is kept in memory, how much is read, and are the true neighbours found?"""

from __future__ import annotations

from velopt.indexing.reduced_precision_scan import NarrowIndex, benchmark


def main() -> None:
    case = benchmark.make(600, 48, queries=1)
    store, query, truth = case.store, case.queries[0], case.truth[0]
    index = NarrowIndex(store.dimensions, store.read)
    for number in range(store.count):
        index.add(store.read([number])[0])
    full, narrow = 8 * store.count * store.dimensions, store.count * store.dimensions
    print(f"{store.count} vectors: {full:,} bytes in full precision, {narrow:,} as bytes")
    print("pool  vectors read  true neighbours found")
    for pool in (10, 20, 40, 600):
        before = store.reads
        found = index.search(query, 10, pool=pool)
        right = len({n for n, _ in found} & {n for n, _ in truth})
        print(f"{pool:4}  {store.reads - before:12}  {right} of 10")
    print(f"with everything in the pool, the answer is exact: {found == truth}")


if __name__ == "__main__":
    main()
