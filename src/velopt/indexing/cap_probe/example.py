"""One search with a few candidates and one with far too many."""

from __future__ import annotations

from collections.abc import Iterator

from velopt.indexing.cap_probe import matches_or_overflow

CITIES = [f"city-{number}" for number in range(5_000)]


def main() -> None:
    read = 0

    def holding(part: str) -> Iterator[int]:
        nonlocal read
        for number, name in enumerate(CITIES):
            if part in name:
                read += 1
                yield number

    def most_visited() -> list[tuple[int, float]]:
        """The other path: a ranking that does not depend on the search."""
        return [(7, 1.0), (42, 0.9)]

    for part in ("999", "city"):
        read = 0
        found = matches_or_overflow(
            holding(part), 10, lambda number: len(CITIES[number]) / 10, most_visited
        )
        where = "other path" if found.overflowed else "scored here"
        print(f"{part!r}: {read} keys read, {found.scored} scored, {where}: {found.matches}")


if __name__ == "__main__":
    main()
