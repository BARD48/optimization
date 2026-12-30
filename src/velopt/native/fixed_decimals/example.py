"""Write a column of numbers, and look at the cases where rounding is easy to get wrong."""

from __future__ import annotations

import time
from array import array

from velopt.bench.data import vectors
from velopt.native.fixed_decimals import baseline, format_fixed, optimized


def main() -> None:
    numbers = array("d", vectors(1, 100_000)[0])
    start = time.perf_counter()
    usual = baseline.format_fixed(numbers)
    middle = time.perf_counter()
    joined = format_fixed(numbers)
    end = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{len(numbers):,} numbers, {len(joined):,} characters")
    print(f"one by one: {(middle - start) * 1000:6.1f} ms")
    print(f"one call:   {(end - middle) * 1000:6.1f} ms")
    print(f"same text: {usual == joined}")
    print("exact halves go to the even digit:", format_fixed([0.125, 0.375, -0.125], 2, " "))
    print("0.15 is stored a little below 0.15:", format_fixed([0.15], 1))
    try:
        format_fixed([1.0, float("nan")])
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
