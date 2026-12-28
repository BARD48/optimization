"""Compare a text with itself, with a corrected copy and with another text."""

from __future__ import annotations

from velopt.bench.data import text
from velopt.documents.equal_first import baseline, text_similarity


def main() -> None:
    page = text(150)
    pairs = {
        "the same text": (page, "".join(list(page))),
        "one word changed": (page, page.replace(page.split()[3], "corrected", 1)),
        "another text": (page, text(150, seed=9)),
        "nothing": (page, ""),
    }
    for label, (a, b) in pairs.items():
        ours, usual = text_similarity(a, b), baseline.text_similarity(a, b)
        print(f"{label:17} {ours:.4f}   same as the matcher: {ours == usual}")


if __name__ == "__main__":
    main()
