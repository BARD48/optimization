"""Which of these calls would threads make faster?"""

from __future__ import annotations

from velopt.measurement.lock_release_probe import baseline, releases_lock
from velopt.measurement.lock_release_probe.benchmark import CASES


def main() -> None:
    print(f"{'call':<26} {'written in C?':<14} {'lets others run?':<17} share")
    for case in CASES.values():
        found = releases_lock(case.call, rounds=5)
        guess = "yes" if baseline.releases_lock(case.function) else "no"
        answer = {True: "yes", False: "no", None: "cannot tell"}[found.releases]
        share = "n/a" if found.share is None else f"{found.share:.2f}"
        print(f"{case.name:<26} {guess:<14} {answer:<17} {share}")


if __name__ == "__main__":
    main()
