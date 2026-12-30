"""The best three results of a stream, by both ways."""

from __future__ import annotations

from collections.abc import Iterator

from velopt.indexing.top_k_heap import baseline, top_k


def results() -> Iterator[tuple[str, int]]:
    """Ten thousand results, made one at a time."""
    for number in range(10_000):
        yield f"item-{number}", number * 7919 % 10_007


def main() -> None:
    best = top_k(results(), 3, key=lambda row: row[1], reverse=True)
    for name, score in best:
        print(f"{name:<10} {score}")
    same = best == baseline.top_k(results(), 3, key=lambda row: row[1], reverse=True)
    print(f"same as sorting all: {same}")
    print(f"ties keep their order: {top_k(['b1', 'a1', 'b2', 'a2'], 3, key=lambda s: s[0])}")


if __name__ == "__main__":
    main()
