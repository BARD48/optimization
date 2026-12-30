"""Where the time goes when lists are normalised with an array library."""

from __future__ import annotations

import time
from importlib.util import find_spec

from experiments.vectors.numpy_normalize import baseline, normalize_with_numpy
from velopt.bench.data import vectors


def main() -> None:
    batch = vectors(200, 1024)
    start = time.perf_counter()
    baseline.normalize_pure(batch)
    print(f"math.hypot, lists:         {(time.perf_counter() - start) * 1000:6.1f} ms")
    if find_spec("numpy") is None:
        print("NumPy is not installed, so there is nothing to compare")
        return
    import numpy as np

    normalize_with_numpy(batch[:1])  # the first call also loads the library
    start = time.perf_counter()
    normalize_with_numpy(batch)
    print(f"NumPy, lists in and out:   {(time.perf_counter() - start) * 1000:6.1f} ms")
    start = time.perf_counter()
    array = np.asarray(batch)
    print(f"  of which list to array:  {(time.perf_counter() - start) * 1000:6.1f} ms")
    start = time.perf_counter()
    array.tolist()
    print(f"  of which array to list:  {(time.perf_counter() - start) * 1000:6.1f} ms")


if __name__ == "__main__":
    main()
