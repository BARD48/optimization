"""Turn several JSON answers into vector text, in threads where that helps."""

from __future__ import annotations

import time

from velopt.bench.data import vector_answer
from velopt.native import native_function
from velopt.native.parallel_batches import BatchError, map_batches
from velopt.vectors import vectors_to_text


def main() -> None:
    answers = [vector_answer(16, 256, seed=seed) for seed in range(8)]
    compiled = native_function("vectors_to_text")

    def native(answer: bytes) -> list[str] | None:
        return compiled(answer, None, True, 6) if compiled else None

    def python(answer: bytes) -> list[str]:
        return vectors_to_text(answer, normalize=True)

    start = time.perf_counter()
    in_a_row = [python(answer) for answer in answers]
    middle = time.perf_counter()
    mapped = map_batches(native if compiled else None, python, answers, workers=4)
    end = time.perf_counter()
    print(f"compiled extension installed: {compiled is not None}")
    print(f"{len(answers)} answers of {len(answers[0]):,} bytes")
    print(f"python, in a row: {(middle - start) * 1000:6.1f} ms")
    print(f"map_batches:      {(end - middle) * 1000:6.1f} ms")
    print(f"same texts in the same order: {in_a_row == mapped}")
    answers[5] = answers[5][:-1]
    try:
        map_batches(native if compiled else None, python, answers, workers=4)
    except BatchError as error:
        print(f"batch {error.index} is damaged: {type(error.__cause__).__name__}")


if __name__ == "__main__":
    main()
