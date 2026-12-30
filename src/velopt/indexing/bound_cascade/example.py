"""Find near duplicates in a list of names and count the exact comparisons."""

from __future__ import annotations

from velopt.indexing.bound_cascade import baseline, best_match, similar_pairs

NAMES = [
    "Northern Lights Bakery",
    "Northern Light Bakery",
    "Harbour Books",
    "Harbor Books",
    "City Museum of Art",
    "Riverside Cycling Club",
]


def main() -> None:
    usual, quick = baseline.similar_pairs(NAMES, 0.85), similar_pairs(NAMES, 0.85)
    for i, j, score in quick.pairs:
        print(f"{score:.2f}  {NAMES[i]}  /  {NAMES[j]}")
    print(f"same pairs: {usual.pairs == quick.pairs}")
    print(f"exact comparisons: {usual.exact} without bounds, {quick.exact} with bounds")
    best = best_match("Harbour Bookz", NAMES, 0.5)
    found = "nothing" if best.index is None else NAMES[best.index]
    print(f"best match for 'Harbour Bookz': {found} ({best.score:.2f}, {best.exact} compared)")


if __name__ == "__main__":
    main()
