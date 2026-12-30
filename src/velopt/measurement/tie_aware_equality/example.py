"""A rewritten search returns four answers. Two of them are right."""

from __future__ import annotations

from velopt.measurement.tie_aware_equality import same_ranking
from velopt.measurement.tie_aware_equality.baseline import equal_lists
from velopt.measurement.tie_aware_equality.optimized import Row


def main() -> None:
    expected: list[Row] = [("a", 0.9), ("b", 0.7), ("c", 0.7), ("d", 0.5), ("e", 0.5), ("f", 0.5)]
    answers: dict[str, list[Row]] = {
        "ties in another order": [("a", 0.9), ("c", 0.7), ("b", 0.7), ("d", 0.5)],
        "another row at the cut": [("a", 0.9), ("b", 0.7), ("c", 0.7), ("f", 0.5)],
        "a row is lost": [("a", 0.9), ("b", 0.7), ("d", 0.5), ("e", 0.5)],
        "a wrong score": [("a", 0.9), ("b", 0.7), ("c", 0.6), ("d", 0.5)],
    }
    print("expected, first four of:", ", ".join(f"{key} {score}" for key, score in expected))
    for title, actual in answers.items():
        match = same_ranking(expected, actual, limit=4)
        usual = "equal" if equal_lists(expected, actual, limit=4) else "different"
        verdict = "same" if match else "DIFFERENT"
        print(f"{title}: {verdict} (as lists: {usual})")
        if match.reason:
            print("  ", match.reason)


if __name__ == "__main__":
    main()
