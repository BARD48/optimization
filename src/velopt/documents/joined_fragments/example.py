"""Repair a torn text layer with the words of a second, imperfect reading."""

from __future__ import annotations

from velopt.documents.joined_fragments import check_coverage, join_fragments, reading_vocabulary
from velopt.documents.joined_fragments.baseline import close_spaced_letters

LAYER = "Public in for ma tion goes in to the re gis ter, sec tion 12, and into the ar chi ve."
READING = "Pubiic information goes in to the register, section l2, and into the archive."


def main() -> None:
    words = reading_vocabulary(READING)
    repaired = join_fragments(LAYER, words)
    print(f"layer:    {LAYER}")
    print(f"letters:  {close_spaced_letters(LAYER)}")
    print(f"repaired: {repaired.text}")
    print(f"joined:   {' | '.join(repaired.joins)}")
    print(f"coverage: {check_coverage(repaired.text, words).share:.0%} of the second reading")


if __name__ == "__main__":
    main()
