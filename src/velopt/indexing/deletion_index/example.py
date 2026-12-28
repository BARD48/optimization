"""Look up misspelt words."""

from __future__ import annotations

from velopt.indexing.deletion_index import FuzzyVocabulary, baseline

WORDS = ["apple", "apply", "ample", "maple", "plum", "plump", "pear", "peach", "grape", "grapes"]


def main() -> None:
    vocabulary = FuzzyVocabulary(WORDS)
    same = True
    for asked in ("aple", "plum", "grapez", "pearl", "melon"):
        found = vocabulary.find(asked)
        same &= found == baseline.find(WORDS, asked)
        print(f"{asked:<7} {found}")
    print(f"same as comparing with all: {same}")
    print(f"{len(vocabulary)} words, {vocabulary.index_entries} index entries")


if __name__ == "__main__":
    main()
