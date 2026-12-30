"""Look at what crosses the border between Python and compiled code in both designs."""

from __future__ import annotations

import time

from experiments.native.per_step_calls import baseline, optimized, vectors_to_text_by_steps
from velopt.bench.data import vector_answer


def main() -> None:
    count, width = 32, 256
    answer = vector_answer(count, width)
    start = time.perf_counter()
    fused = baseline.vectors_to_text(answer, normalize=True)
    middle = time.perf_counter()
    steps = vectors_to_text_by_steps(answer, normalize=True)
    end = time.perf_counter()
    print(f"compiled extension installed: {optimized._native is not None}")
    print(f"{count} vectors of {width} numbers in {len(answer):,} bytes")
    print(f"all in one call: {(middle - start) * 1000:7.2f} ms, float objects made: 0")
    # Parsing and normalising return numbers; normalising and formatting convert them back.
    print(
        f"three calls:     {(end - middle) * 1000:7.2f} ms, float objects made: {2 * count * width}"
    )
    print("(both counts are for the compiled path)")
    print(f"same text: {fused == steps}")


if __name__ == "__main__":
    main()
