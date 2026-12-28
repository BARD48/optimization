"""Most items are settled by their length; only those near the limit are counted."""

from __future__ import annotations

from velopt.serialization.cheap_unit_bound import CheapBound


def main() -> None:
    counted: list[str] = []

    def tokens(text: str) -> int:
        counted.append(text)
        return len(text.split())

    bound = CheapBound(50, tokens)
    bound.calibrate("prose", ["a few short words to learn from", "somewhat longer wording here"])
    counted.clear()
    for words in (3, 10, 45, 55, 400):
        text = "several " * words
        verdict = bound.check(text, "prose")
        how = "counted" if verdict.counted is not None else "by bytes"
        print(f"{verdict.size:>5} bytes: {'fits' if verdict.fits else 'too long':>8} ({how})")
    print(f"exact counts: {len(counted)} of 5")


if __name__ == "__main__":
    main()
