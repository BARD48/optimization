"""A judge that likes the first place, asked once and asked twice."""

from __future__ import annotations

from velopt.measurement.swapped_judgement import baseline, judge_pairs


def favours_first(left: str, right: str) -> str:
    """Longer is better, but the second must be clearly longer to beat the first."""
    return "second" if len(right) > len(left) + 3 else "first"


PAIRS = [
    ("a short answer", "a much longer and fuller answer"),
    ("equal one", "equal two"),
    ("slightly longer one", "slightly long one"),
]


def main() -> None:
    once = baseline.judge_once(PAIRS, favours_first)
    tally = judge_pairs(PAIRS, favours_first)
    for (a, b), single, verdict in zip(PAIRS, once, tally.verdicts, strict=True):
        print(f"{a!r} or {b!r}: once {single}, swapped {verdict.winner}")
    print(f"disagreements: {tally.disagreements}")


if __name__ == "__main__":
    main()
