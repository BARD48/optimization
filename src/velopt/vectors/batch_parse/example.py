"""Read vectors that were stored as text, one text for each row."""

from __future__ import annotations

import json
import time

from velopt.bench.data import vectors
from velopt.vectors.batch_parse import baseline, parse_vector_batch


def main() -> None:
    rows = [json.dumps(vector) for vector in vectors(2_000, 32)]
    start = time.perf_counter()
    usual = baseline.parse_vector_batch(rows, dims=32)
    middle = time.perf_counter()
    batch = parse_vector_batch(rows, dims=32)
    end = time.perf_counter()
    print("2,000 texts with 32 components each")
    print(f"one after the other: {(middle - start) * 1000:6.1f} ms")
    print(f"all together:        {(end - middle) * 1000:6.1f} ms, same: {usual == batch}")
    for wrong in ("[1, 2, NaN]", "[1, 2]", "[1, 2, 3], [4, 5, 6]", "[1, 2, 3"):
        try:
            parse_vector_batch(["[0, 0, 0]", wrong], count=2, dims=3)
        except ValueError as error:
            print(f"{wrong!r}: {error}")


if __name__ == "__main__":
    main()
