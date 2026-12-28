"""Requests are counted by path, and somebody tries out random ones."""

from __future__ import annotations

from collections import Counter

from velopt.measurement.label_budget import LabelBudget, baseline
from velopt.measurement.label_budget.benchmark import paths


def main() -> None:
    requests = paths(20_000)
    everything = baseline.count_by_label(requests)
    budget = LabelBudget(10)
    for known in ("/", "/login", "/search"):
        budget.label(known)
    counts = Counter(budget.label(path) for path in requests)
    print(f"{len(requests):,} requests")
    print(f"  any label:   {len(everything):>6,} series, {everything.total():,} counted")
    print(f"  with budget: {len(counts):>6,} series, {counts.total():,} counted")
    print(f"  put under 'other': {budget.folded:,}")
    for path, count in counts.most_common(4):
        print(f"    {path:<10} {count:>6,}")


if __name__ == "__main__":
    main()
