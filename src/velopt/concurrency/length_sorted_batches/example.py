"""Look at the batches: dots are padding."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.concurrency.length_sorted_batches import PaddedBatch, baseline, batches_by_length

TEXT = "a characteristic of lists is that an extraordinary word is in it"
WORDS = TEXT.split(" ")


def show(name: str, batches: Iterable[PaddedBatch[str]]) -> None:
    cells = 0
    print(name)
    for batch in batches:
        cells += batch.cells
        print("   ", " | ".join(item.ljust(batch.longest, ".") for item in batch.items))
    print(f"    {cells} cells for {sum(map(len, WORDS))} letters")


def main() -> None:
    show("as they come:", baseline.batches_in_order(WORDS, budget=45))
    show("sorted by length:", batches_by_length(WORDS, budget=45))


if __name__ == "__main__":
    main()
