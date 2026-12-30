"""Patterns from a configuration file, judged before they are used."""

from __future__ import annotations

import time

from velopt.reliability.regex_guard import UnsafePattern, baseline, check_pattern


def main() -> None:
    for pattern in (
        r"^\d{4}-\d{2}-\d{2}$",
        r"[\w.+-]+@[\w-]+\.[\w.-]+",
        r"(?:[a-z]+,)*[a-z]+",
        r"(a+)+$",
        r"(\w+\s?)*$",
        r"\s*;?\s*$",
        r"a?a?a?a?a?a?a?a?a?a?a?a?aaaaaaaaaaaa",
        r"(\w)\1",
    ):
        try:
            check_pattern(pattern)
            print(f"{pattern:<40} ok")
        except UnsafePattern as error:
            print(f"{pattern:<40} refused: {error}")
    print("what the refused (a+)+$ does without a check:")
    for size in (14, 17, 20):
        start = time.perf_counter()
        baseline.search(r"(a+)+$", "a" * size + "!")
        print(f"  {size} characters: {(time.perf_counter() - start) * 1000:7.1f} ms")


if __name__ == "__main__":
    main()
