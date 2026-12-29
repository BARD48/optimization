"""A made-up search that answers a little differently every time, before and after a change."""

from __future__ import annotations

from velopt.measurement.self_disagreement import (
    Observable,
    baseline,
    compare_versions,
    same_set,
)
from velopt.measurement.self_disagreement.benchmark import simulate


def main() -> None:
    old = [simulate(seed) for seed in (1, 2)]
    for label, options in (("harmless change", {}), ("loses two items", {"lost": 2})):
        new = [simulate(seed, **options) for seed in (3, 4)]
        changed = len(baseline.changed_inputs(old[0], new[0]))
        found = compare_versions(old, new, [Observable("items", same_set, margin=0.05)])
        items = found.observables["items"]
        print(f"{label}: one run each says {changed} of {len(old[0])} inputs changed")
        print(
            f"  disagreement: old with itself {items.within_old:.2f}, across {items.across:.2f},"
            f" excess {items.excess:+.2f} [{items.excess_low:+.2f}, {items.excess_high:+.2f}]"
        )
        print(f"  verdict: {found.verdict}")


if __name__ == "__main__":
    main()
