"""Compute results for two batches that overlap and contain duplicates."""

from __future__ import annotations

from velopt.caching.batch_reuse import compute_missing


def main() -> None:
    def model(batch: list[str]) -> list[int]:
        print(f"  the model gets {batch}")
        return [len(text) for text in batch]

    store: dict[tuple[str, str], int] = {}
    for batch in (["one", "three", "one"], ["three", "seventeen", "one"], ["one", "three"]):
        print(f"batch {batch}")
        results = compute_missing(batch, model, store=store, key=lambda text: ("model-1", text))
        print(f"  results {results}")


if __name__ == "__main__":
    main()
