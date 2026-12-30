"""Three comparisons with the same true gain of 4 %, on machines with more and more noise."""

from __future__ import annotations

from velopt.measurement.paired_interval import baseline, paired_bootstrap, sign_test
from velopt.measurement.paired_interval.benchmark import trial


def main() -> None:
    print("the candidate really costs 0.96 of the reference; 20 pairs (simulated)")
    for noise in (0.01, 0.05, 0.25):
        reference, candidate = trial(0.96, pairs=20, noise=noise, seed=2)
        found = paired_bootstrap(reference, candidate)
        verdict = "clear" if found.clear else "not clear"
        print(f"noise {noise:.0%}")
        print(f"  ratio of the means: {baseline.ratio(reference, candidate):.3f}")
        print(
            f"  with its interval:  {found.ratio:.3f} [{found.low:.3f}, {found.high:.3f}]", verdict
        )
        print(f"  sign test:          p = {sign_test(reference, candidate):.4f}")


if __name__ == "__main__":
    main()
