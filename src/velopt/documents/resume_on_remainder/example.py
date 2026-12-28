"""Twelve pages, a reader that loses its place, and one page nobody can read."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from velopt.documents.resume_on_remainder import baseline, process_with_remainder

PAGES = [f"text of page {number}" for number in range(12)]
PAGES[7] = "a coffee stain"
runs: list[str] = []


def read(region: Sequence[str]) -> Iterator[str]:
    """Repeats itself after five pages, and breaks at the stain."""
    runs.append(f"{PAGES.index(region[0])}-{PAGES.index(region[-1])}")
    for count, page in enumerate(region):
        if "stain" in page:
            raise OSError("not readable")
        yield (page if count < 5 else region[4]).upper()


def belongs(page: str, result: str) -> bool:
    return result == page.upper()


def main() -> None:
    result = process_with_remainder(PAGES, read, belongs)
    print(f"read: {list(result.done)}")
    print(f"not readable: {result.failed}")
    print(f"left: {list(result.rest)}")
    print(f"{result.runs} runs over the pages {', '.join(runs)}: {result.units_sent} pages sent")
    again = baseline.process_again(PAGES, read, belongs, max_runs=result.runs)
    print(f"all again, as often: {again.units_sent} pages sent, {len(again.done)} results")


if __name__ == "__main__":
    main()
