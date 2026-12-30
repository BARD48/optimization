"""Score many short rows against one query, with one call for all of them."""

from __future__ import annotations

import time
from array import array

from velopt.bench.data import vectors
from velopt.native.coarse_call import baseline, dot_each, dot_many, optimized


def main() -> None:
    rows = vectors(5000, 16)
    matrix = memoryview(array("d", (value for row in rows for value in row)))
    query = memoryview(array("d", rows[17]))
    start = time.perf_counter()
    one_by_one = baseline.dot_many(matrix, query)
    middle = time.perf_counter()
    together = dot_many(matrix, query)
    end = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{len(rows)} rows of {len(query)} numbers")
    print(f"one Python call for each row: {(middle - start) * 1000:6.1f} ms")
    print(f"one call for all rows:        {(end - middle) * 1000:6.1f} ms")
    print(f"same numbers: {one_by_one == together}")
    arriving = (row for row in rows)
    print(f"rows that arrive one by one: same {list(dot_each(arriving, query)) == together}")
    print(f"best row: {max(range(len(rows)), key=together.__getitem__)}")


if __name__ == "__main__":
    main()
