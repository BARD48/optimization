"""Import a few notes again and find the labelled ones."""

from __future__ import annotations

from velopt.measurement.reanchored_labels import (
    Label,
    content_digest,
    reanchor,
    score_answers,
)
from velopt.measurement.reanchored_labels.baseline import count_hits

OPENING = "The reading room opens at nine on weekdays and at ten on Saturdays."
LOANS = (
    "Books can be borrowed for four weeks. A loan can be renewed twice if nobody else is "
    "waiting for the book, at the desk or by telephone."
)
GONE = "The old cloakroom on the ground floor takes bags and umbrellas."

LABELS = [
    Label("hours", "17", OPENING, content_digest(OPENING)),
    Label("loans", "18", LOANS, content_digest(LOANS)),
    Label("bags", "19", GONE, content_digest(GONE)),
]

#: After the import: new identifiers, one note cut in two, one rewritten.
ITEMS = {
    "a1": OPENING,
    "a2": "Books can be borrowed for four weeks. A loan can be renewed twice",
    "a3": "if nobody else is waiting for the book, at the desk or by telephone. Fines apply.",
    "a4": "Bags are stored in lockers now.",
}


def main() -> None:
    answers = {"hours": ["a1"], "loans": ["a3"], "bags": ["a4"]}
    expected = [(label.case, label.old_id) for label in LABELS]
    print(f"hits by the old identifiers: {count_hits(expected, answers)} of {len(LABELS)}")
    anchors = reanchor(LABELS, ITEMS, words=6)
    for anchor in anchors:
        print(
            f"  {anchor.label.case:6} {anchor.how:10} {', '.join(anchor.ids) or '-':7}"
            f" share {anchor.share:.1f} {anchor.reason}"
        )
    score = score_answers(anchors, answers)
    print(f"hits found again: {len(score.hit)} of {score.total}")
    print(f"unresolved: {sorted(case for case, _ in score.unresolved)}")


if __name__ == "__main__":
    main()
