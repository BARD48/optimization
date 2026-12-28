"""On a noisy machine: how often is equal code called faster, and is a real gain found?"""

from __future__ import annotations

from velopt.measurement.noise_floor import against_noise, baseline
from velopt.measurement.noise_floor.benchmark import noisy

DAYS = 12


def main() -> None:
    one = against_noise(noisy(1.0, "a"), noisy(1.0, "b"))
    print("every run varies by about 8 % (simulated costs)")
    print(
        f"one comparison of equal code: ratio {one.ratio:.3f}, floor {one.floor:.3f}:", one.verdict
    )
    for title, truth in (("the same code twice", 1.0), ("really 20 % cheaper", 0.8)):
        naive = checked = 0
        for day in range(DAYS):
            reference, candidate = f"old {truth} {day}", f"new {truth} {day}"
            _, claim = baseline.compare(noisy(1.0, reference), noisy(truth, candidate))
            result = against_noise(noisy(1.0, reference), noisy(truth, candidate))
            naive += claim != "no difference"
            checked += result.verdict != "no difference"
        print(f"{title}, {DAYS} comparisons; a difference was reported by")
        print(f"  the ratio of the means: {naive:>2} times")
        print(f"  the check with noise:   {checked:>2} times")


if __name__ == "__main__":
    main()
