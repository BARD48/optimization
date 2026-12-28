"""Turn an answer with numbered vectors into text, and see an irregular one refused."""

from __future__ import annotations

import time

from velopt.bench.data import vector_answer
from velopt.native.fused_vectors import VectorError, baseline, optimized, vectors_to_text


def main() -> None:
    answer = vector_answer(32, 512)
    start = time.perf_counter()
    usual = baseline.vectors_to_text(answer, normalize=True)
    middle = time.perf_counter()
    fused = vectors_to_text(answer, normalize=True)
    end = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"answer: {len(answer):,} bytes, {len(fused)} vectors")
    print(f"step by step: {(middle - start) * 1000:6.1f} ms")
    print(f"one call:     {(end - middle) * 1000:6.1f} ms")
    print(f"same text: {usual == fused}")
    print(f"the first vector starts with {fused[0][:40]}...")
    try:
        vectors_to_text(b'{"items": [{"index": 1, "vector": [0.5]}]}')
    except VectorError as error:
        print(f"an answer with a gap: {error}")


if __name__ == "__main__":
    main()
