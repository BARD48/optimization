"""Read the small count at the end of a large answer, whichever parser is there."""

from __future__ import annotations

import time

from velopt.bench.data import vector_answer
from velopt.native.selective_json import FieldError, baseline, extract_field, native_available


def main() -> None:
    answer = vector_answer(64, 512)
    start = time.perf_counter()
    usual = baseline.extract_field(answer, "usage")
    middle = time.perf_counter()
    member = extract_field(answer, "usage")
    end = time.perf_counter()
    print(f"compiled extension installed: {native_available()}")
    print(f"answer: {len(answer):,} bytes, nearly all of it numbers")
    print(f"decode everything: {usual} in {(middle - start) * 1000:6.1f} ms")
    print(f"decode one member: {member} in {(end - middle) * 1000:6.1f} ms")
    for title, damaged in (("last byte lost", answer[:-1]), ("not an object", b"[1, 2]")):
        try:
            extract_field(damaged, "usage")
        except FieldError as error:
            print(f"{title}: FieldError: {error}")
        except ValueError as error:
            print(f"{title}: {type(error).__name__}, as from json.loads")


if __name__ == "__main__":
    main()
