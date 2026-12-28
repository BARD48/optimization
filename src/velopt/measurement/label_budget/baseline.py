"""The usual way: whatever the caller passes becomes a label."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable


def count_by_label(labels: Iterable[str]) -> Counter[str]:
    """One series for each different label, however many there are."""
    series: Counter[str] = Counter()
    for label in labels:
        series[label] += 1
    return series
