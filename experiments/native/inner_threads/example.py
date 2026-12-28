"""The same dot products with threads outside and inside the compiled call."""

from __future__ import annotations

import time
from array import array

from experiments.native.inner_threads import baseline, dot_many_threads, optimized
from velopt.bench.data import vectors


def main() -> None:
    rows, width = 2000, 128
    packed = array("d", (value for row in vectors(rows, width) for value in row)).tobytes()
    matrix = memoryview(packed).cast("d")
    query = memoryview(array("d", vectors(1, width, seed=2)[0]).tobytes()).cast("d")
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{rows} rows of {width} numbers")
    expected = None
    for title, run in (
        ("one thread", lambda: dot_many_threads(matrix, query)),
        ("three threads of the caller", lambda: baseline.dot_many(matrix, query, threads=3)),
        ("three threads inside the call", lambda: dot_many_threads(matrix, query, threads=3)),
    ):
        start = time.perf_counter()
        answers = run()
        taken = time.perf_counter() - start
        expected = expected or answers
        print(f"{title:<30} {taken * 1000:7.2f} ms, same answers: {answers == expected}")


if __name__ == "__main__":
    main()
