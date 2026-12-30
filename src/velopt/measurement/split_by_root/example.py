"""Twenty wordings of five questions, and what a random split does to them."""

from __future__ import annotations

from velopt.measurement.split_by_root import assign_split, split_leaks
from velopt.measurement.split_by_root.baseline import random_split

QUESTIONS = ("opening hours", "return a parcel", "change password", "find a shop", "lost card")
CHANGES = ("original", "with a typo", "translated", "shortened")


def main() -> None:
    cases = [(question, change) for question in QUESTIONS for change in CHANGES]
    shuffled = random_split([f"{q} ({c})" for q, c in cases], test_share=0.4)
    leaks = split_leaks((q, shuffled[f"{q} ({c})"]) for q, c in cases)
    print(f"random split: {len(leaks)} of {len(QUESTIONS)} questions are on both sides")

    shares = {"tune": 0.6, "test": 0.4}
    assigned = {question: assign_split(question, shares) for question in QUESTIONS}
    leaks = split_leaks((q, assigned[q]) for q, _ in cases)
    print(f"split by root: {len(leaks)} questions are on both sides")
    for question, split in assigned.items():
        print(f"  {split:5} all {len(CHANGES)} wordings of {question!r}")

    many = [assign_split(f"question {n}", shares) for n in range(10_000)]
    print(f"of 10,000 questions {many.count('test') / len(many):.1%} would be for testing")


if __name__ == "__main__":
    main()
