"""A question with two parts, answered with one final stage."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.indexing.merge_then_final import baseline, search_parts

FOUND = {
    "price of the pump": ["price list", "pump manual", "offer 2"],
    "weight of the pump": ["data sheet", "pump manual", "price list"],
}
WORTH = {"price list": 0.8, "pump manual": 0.5, "offer 2": 0.3, "data sheet": 0.9}


def main() -> None:
    def final(candidates: Sequence[str]) -> Sequence[float]:
        print(f"  final stage for {len(candidates)}: {', '.join(candidates)}")
        return [WORTH[candidate] for candidate in candidates]

    print("a search for each part:")
    usual = baseline.search_each(FOUND, FOUND.__getitem__, final, 2)
    print("merged first:")
    found = search_parts(FOUND, FOUND.__getitem__, final, 2)
    print(f"scored {usual.scored} and {found.scored}; same answer: {usual.hits == found.hits}")
    print(f"best: {found.hits}")
    print("with room for only two, each part keeps its best:")
    search_parts(FOUND, FOUND.__getitem__, final, 2, max_final=2)


if __name__ == "__main__":
    main()
