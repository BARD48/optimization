"""Compare long readings of a page: the same numbers as the matcher's."""

from __future__ import annotations

from velopt.bench.data import text
from velopt.documents.substring_similarity import baseline, matching_blocks, similarity
from velopt.documents.substring_similarity.benchmark import edited


def main() -> None:
    page = text(600)
    for label, other in (
        ("one sign changed", edited(page, len(page))),
        ("a sign in 100", edited(page, 100)),
        ("another text", text(600, seed=9)),
    ):
        ours = similarity(page, other)
        print(
            f"{label:17} {ours:.4f} in {len(matching_blocks(page, other)) - 1} blocks,"
            f" same as the matcher: {ours == baseline.similarity(page, other)}"
        )


if __name__ == "__main__":
    main()
