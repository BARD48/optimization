"""Six runs of eight hours. Two of them leak."""

from __future__ import annotations

from velopt.measurement.soak_verdict import assess_growth, baseline
from velopt.measurement.soak_verdict.benchmark import KINDS, series


def main() -> None:
    print(f"{'run':<24} {'leaks':<6} {'last - first':<13} verdict")
    for kind in KINDS:
        samples = series(kind, count=960, seed=3)
        naive = "leak" if baseline.grew(samples, tolerance_per_hour=1.0) else "no leak"
        verdict = assess_growth(samples, tolerance_per_hour=1.0)
        leaks = "yes" if KINDS[kind].leak else "no"
        print(f"{kind:<24} {leaks:<6} {naive:<13} {verdict.kind}: {verdict.reason}")


if __name__ == "__main__":
    main()
