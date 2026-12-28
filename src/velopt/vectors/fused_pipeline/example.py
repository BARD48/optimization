"""Turn a shuffled answer into the texts a vector column takes."""

from __future__ import annotations

import time

from velopt.bench.data import vector_answer
from velopt.vectors.fused_pipeline import VectorError, baseline, vectors_to_text


def main() -> None:
    small = (
        b'{"items": [{"index": 1, "vector": [0, -0.0, 2.5]},'
        b' {"index": 0, "vector": [3, 4, 9.75]}], "model": "any"}'
    )
    print("two vectors, in index order, cut to two components and normalised:")
    for text in vectors_to_text(small, dims=2, normalize=True):
        print(f"  {text}")

    answer = vector_answer(32, 768)
    start = time.perf_counter()
    steps = baseline.vectors_to_text(answer, dims=256, normalize=True)
    middle = time.perf_counter()
    fused = vectors_to_text(answer, dims=256, normalize=True)
    end = time.perf_counter()
    print(f"answer of 32 vectors with 768 components, {len(answer):,} bytes")
    print(f"step by step: {(middle - start) * 1000:6.1f} ms")
    print(f"in one pass:  {(end - middle) * 1000:6.1f} ms, same text: {fused == steps}")

    try:
        vectors_to_text(b'{"items": [{"index": 1, "vector": [1]}]}')
    except VectorError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
