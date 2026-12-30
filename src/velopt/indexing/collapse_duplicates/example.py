"""Three places for an expensive stage, and a ranked list with copies."""

from __future__ import annotations

from velopt.indexing.collapse_duplicates import baseline, distinct_first_k

RANKED = [
    ("manual 2023.pdf", "Rinse the filter once a month."),
    ("manual 2024.pdf", "Rinse the filter  once a month."),
    ("web page", "Rinse the filter\nonce a month."),
    ("service sheet", "Replace the filter after a year."),
    ("offer", "A filter costs twelve euros."),
    ("old web page", "Rinse the filter once a month."),
]


def main() -> None:
    def text(item: tuple[str, str]) -> str:
        return item[1]

    print("best three:")
    for one in baseline.first_k(RANKED, 3, text=text):
        print(f"  {' '.join(one.item[1].split())}")
    print("three different texts:")
    for one in distinct_first_k(RANKED, 3, text=text):
        print(f"  {one.item[1]}  [{', '.join(name for name, _ in one.copies)}]")


if __name__ == "__main__":
    main()
