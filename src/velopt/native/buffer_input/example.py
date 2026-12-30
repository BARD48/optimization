"""The same numbers as a list and as a buffer."""

from __future__ import annotations

import sys
import time
from array import array

from velopt.bench.data import vectors
from velopt.native.buffer_input import baseline, optimized, sum_of_squares


def main() -> None:
    numbers = vectors(1, 200_000)[0]
    packed = array("d", numbers)
    start = time.perf_counter()
    from_list = baseline.sum_of_squares(numbers)
    middle = time.perf_counter()
    from_buffer = sum_of_squares(packed)
    end = time.perf_counter()
    objects = sys.getsizeof(numbers) + sum(map(sys.getsizeof, numbers))
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{len(numbers):,} numbers")
    print(f"list of floats: {objects:>10,} bytes, {(middle - start) * 1000:6.2f} ms")
    print(f"array('d'):     {sys.getsizeof(packed):>10,} bytes, {(end - middle) * 1000:6.2f} ms")
    print(f"same sum: {from_list == from_buffer}")
    print(f"every second number: {sum_of_squares(memoryview(packed)[::2]):.6f}")
    try:
        sum_of_squares(array("f", [1.0]))
    except ValueError as error:
        print(f"single precision is refused: {error}")


if __name__ == "__main__":
    main()
