"""Check a long list of numbers before it is handed on."""

from __future__ import annotations

import random
import time

from velopt.native.digit_runs import NumberListError, baseline, count_numbers, optimized


def main() -> None:
    print(count_numbers(b"0.25,-3,1e-7"), "numbers")
    try:
        count_numbers(b"0.25,,1e-7")
    except NumberListError as error:
        print(f"refused: {error}")

    pick = random.Random(7)
    data = ",".join(str(pick.random()) for _ in range(100_000)).encode()
    begin = time.perf_counter()
    expected = baseline.count_numbers(data)
    middle = time.perf_counter()
    count = count_numbers(data)
    done = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{count:,} numbers in {len(data):,} bytes")
    print(f"split and regex: {(middle - begin) * 1000:6.1f} ms")
    print(f"count_numbers:   {(done - middle) * 1000:6.1f} ms")
    print(f"same count: {expected == count}")


if __name__ == "__main__":
    main()
