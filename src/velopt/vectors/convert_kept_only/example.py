"""Keep 256 components of a vector that was stored with 3072."""

from __future__ import annotations

import json
import time

from velopt.bench.data import vectors
from velopt.vectors.convert_kept_only import baseline, parse_prefix


def main() -> None:
    texts = [json.dumps(vector) for vector in vectors(20, 3072)]
    start = time.perf_counter()
    usual = [baseline.parse_prefix(text, 256) for text in texts]
    middle = time.perf_counter()
    kept = [parse_prefix(text, 256) for text in texts]
    end = time.perf_counter()
    print("20 vectors of 3072 components, 256 of each are kept")
    print(f"convert all, then cut: {(middle - start) * 1000:6.1f} ms")
    print(f"convert the kept ones: {(end - middle) * 1000:6.1f} ms, same floats: {usual == kept}")
    for text in ("[0.5, 1.5, 2.x]", '[0.5, 1.5, "2.5"]', "[0.5]"):
        try:
            parse_prefix(text, 2)
        except ValueError as error:
            print(f"{text}: {error}")


if __name__ == "__main__":
    main()
