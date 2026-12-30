"""Count words regardless of case and accents, and count the calls."""

from __future__ import annotations

from velopt.indexing.distinct_first import baseline, transform_counts
from velopt.indexing.distinct_first.benchmark import fold


def main() -> None:
    text = ["Café", "tea", "CAFÉ", "cafe", "Tea", "café", "tea", "water", "Café", "tea"]
    calls = 0

    def counted(word: str) -> str:
        nonlocal calls
        calls += 1
        return fold(word)

    usual = baseline.transform_counts(text, counted)
    print(f"every occurrence:      {calls:>2} calls, {usual}")
    calls = 0
    quick = transform_counts(text, counted)
    print(f"different values only: {calls:>2} calls, {quick}")
    print(f"same counts and order: {list(usual.items()) == list(quick.items())}")


if __name__ == "__main__":
    main()
