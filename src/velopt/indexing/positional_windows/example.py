"""Find a sentence again although some of its words were changed."""

from __future__ import annotations

from velopt.indexing.positional_windows import baseline, find_similar_windows

TEXT = (
    "the quick brown fox jumps over the lazy dog while the quick red fox runs over the sleepy dog "
    "and the slow brown bear walks around the lazy cat"
)
SENTENCES = ("the quick brown fox jumps", "over the lazy dog")


def main() -> None:
    text = TEXT.split()
    patterns = [sentence.split() for sentence in SENTENCES]
    for allowed in (0, 1, 2):
        found = find_similar_windows(text, patterns, allowed)
        print(f"at most {allowed} differences:")
        for window in found:
            words = text[window.start : window.start + len(patterns[window.pattern])]
            print(f"  word {window.start:>2}, {window.differences} different: {' '.join(words)}")
        same = found == baseline.find_similar_windows(text, patterns, allowed)
        print(f"  same as comparing every window: {same}")


if __name__ == "__main__":
    main()
