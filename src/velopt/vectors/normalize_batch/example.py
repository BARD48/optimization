"""Normalise a batch, and two vectors that a plain sum of squares cannot handle."""

from __future__ import annotations

import math
import time

from velopt.bench.data import vectors
from velopt.vectors.normalize_batch import baseline, normalize, normalize_batch


def main() -> None:
    batch = vectors(100, 768)
    start = time.perf_counter()
    baseline.normalize_batch(batch)
    middle = time.perf_counter()
    result = normalize_batch(batch)
    end = time.perf_counter()
    print("100 vectors of 768 components")
    print(f"a loop over the squares: {(middle - start) * 1000:6.2f} ms")
    print(f"math.hypot:              {(end - middle) * 1000:6.2f} ms")
    print(f"length of the first: {math.hypot(*result[0]):.15f}")
    for vector in ([3e200, 4e200], [3e-200, 4e-200]):
        try:
            usual = str(baseline.normalize(vector))
        except (ValueError, OverflowError) as error:
            usual = str(error)
        print(f"{vector}: loop {usual}, hypot {normalize(vector)}")
    try:
        normalize_batch([[1.0, 0.0], [0.0, 0.0]], zero="error")
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
