"""Read the small count at the end of a large answer full of numbers."""

from __future__ import annotations

import time

from velopt.bench.data import vector_answer
from velopt.serialization.extract_field import FieldError, baseline, extract_field


def main() -> None:
    answer = vector_answer(64, 512)
    start = time.perf_counter()
    usual = baseline.extract_field(answer, "usage")
    middle = time.perf_counter()
    direct = extract_field(answer, "usage")
    end = time.perf_counter()
    print(f"answer: {len(answer):,} bytes, nearly all of it numbers")
    print(f"decode everything: {usual} in {(middle - start) * 1000:6.1f} ms")
    print(f"decode one member: {direct} in {(end - middle) * 1000:6.1f} ms")
    print(f"missing, with a default: {extract_field(answer, 'error', None)}")
    try:
        extract_field(answer[:-1], "usage")
    except ValueError as error:
        print(f"last byte lost: {type(error).__name__}")
    try:
        extract_field("[1, 2]", "usage")
    except FieldError as error:
        print(f"not an object: {error}")


if __name__ == "__main__":
    main()
