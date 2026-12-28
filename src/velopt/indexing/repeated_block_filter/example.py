"""Four pages of a manual, with and without what every page repeats."""

from __future__ import annotations

from velopt.indexing.repeated_block_filter import page_furniture

BODIES = [
    "Open the cover and take out the filter.",
    "Rinse the filter with cold water.\nDo not use soap.",
    "Let the filter dry for a day.",
    "Close the cover.",
]


def main() -> None:
    pages = [
        f"Pump manual\nContents | Safety | Service\n{body}\n- {number} -"
        for number, body in enumerate(BODIES, 1)
    ]
    found = page_furniture(pages)
    print("left out:")
    for line, count in found.furniture:
        print(f"  {line!r} on {count} pages")
    print("kept:")
    for number in range(len(pages)):
        print(f"  page {number + 1}: {found.text(number)!r}")
    before, after = sum(map(len, pages)), sum(map(len, found.texts()))
    print(f"{before} characters before, {after} after")
    print(f"the original is still there: {found.originals[1] == pages[1]}")


if __name__ == "__main__":
    main()
