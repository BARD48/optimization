"""The same code twice, on a simulated machine that slows down while the second is measured."""

from __future__ import annotations

from velopt.measurement.speed_covariate import adjust_for_speed, baseline
from velopt.measurement.speed_covariate.benchmark import simulate


def main() -> None:
    print("the candidate really costs the same; its runs met a slower machine")
    runs = simulate(truth=1.0, drift=0.15, seed=4)
    arms = [[(r.measure, r.speed) for r in runs if r.variant == name] for name in ("old", "new")]
    print(f"  drifted runs thrown away: {baseline.ratio_without_drifted(*arms)}")
    found = adjust_for_speed(runs, reference="old", candidate="new")
    print(f"  as measured:              {found.raw:.3f}")
    print(f"  at equal speed:           {found.ratio:.3f} [{found.low:.3f}, {found.high:.3f}]")
    print(f"  exponent {found.exponent:.2f}, speed explains {found.explained:.0%}, p {found.p:.2f}")
    print(f"  verdict: {found.verdict}")
    for warning in found.warnings:
        print(f"  warning: {warning}")


if __name__ == "__main__":
    main()
