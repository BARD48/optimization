"""Edit a sentence and see which tokens each edit touches."""

from __future__ import annotations

from velopt.indexing.local_retokenize import TokenizedText, baseline

PATTERN = r"\w+|[^\w\s]"


def main() -> None:
    sentence = "The quick fox jumps over the lazy dog, and nobody minds."
    document = TokenizedText(sentence, PATTERN)
    print(f"{len(document)} tokens: {document.tokens()}")
    for place, length, new in ((10, 0, "brown "), (3, 1, ""), (38, 0, "very")):
        change = document.edit(place, place + length, new)
        added = [document.text[first:last] for first, last in change.added]
        print(f"{document.text}\n  token {change.index}: {change.removed} removed, added {added}")
    full = baseline.Retokenized(document.text, PATTERN)
    print(f"same as scanning everything: {document.spans() == full.spans()}")


if __name__ == "__main__":
    main()
