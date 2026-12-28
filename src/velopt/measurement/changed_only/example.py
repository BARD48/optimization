"""A last step that corrects dates in a few answers, scored by a judge with moods."""

from __future__ import annotations

import random

from velopt.measurement.changed_only import compare_changed
from velopt.measurement.changed_only.baseline import compare_all


def main() -> None:
    pick = random.Random(11)
    before = {n: f"answer {n}" + (" on 2024-13-01" if n % 20 == 0 else "") for n in range(200)}
    after = {case: text.replace("2024-13-01", "2024-01-13") for case, text in before.items()}

    calls = 0

    def judge(case: int, text: str) -> float:
        nonlocal calls
        calls += 1
        return (0.4 if "2024-13" in text else 0.8) + pick.gauss(0, 0.2)

    print("true effect on all answers:       +0.020")
    print(f"scoring everything:               {compare_all(before, after, judge):+.3f}, ", end="")
    print(f"{calls} scores")
    result = compare_changed(before, after, judge)
    print(f"scoring what changed:             {result.mean_difference:+.3f}, ", end="")
    print(f"{result.scorer_calls} scores")
    print(
        f"the step touched {result.share_changed:.0%} of the answers; there it brings "
        f"{result.mean_when_changed:+.2f} ({result.better} better, {result.worse} worse)"
    )


if __name__ == "__main__":
    main()
