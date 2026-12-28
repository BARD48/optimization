"""Look for two words in a sentence, whatever ending they have there."""

from __future__ import annotations

from velopt.indexing.variant_set import VariantMatcher, baseline

TEXT = "she walked home and saw two foxes walking by a parked car"
SUFFIXES = ("s", "es", "ed", "ing")


def main() -> None:
    text = TEXT.split()
    wanted = ["walk", "fox", "cars", "he"]
    matcher = VariantMatcher(wanted, SUFFIXES)
    pairs = matcher.matches(text)
    for word, form in sorted(pairs):
        print(f"{word:>5} finds {form}")
    print(f"same as comparing pair by pair: {pairs == baseline.matches(wanted, text, SUFFIXES)}")
    print(f"'he' does not find 'hes', the stem is too short: {not matcher.any(['hes'])}")


if __name__ == "__main__":
    main()
