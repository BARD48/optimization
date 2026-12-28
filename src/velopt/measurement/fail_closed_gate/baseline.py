"""The usual way: exit with an error if something is worse, and with 0 otherwise."""

from __future__ import annotations

from collections.abc import Mapping
from statistics import median

from velopt.measurement.fail_closed_gate.optimized import Figures, MetricLimit


def exit_code(
    reference: Figures | None, candidate: Figures | None, limits: Mapping[str, MetricLimit]
) -> int:
    """1 if a metric that both sides have is beyond its limit, else 0."""
    for name, limit in limits.items():
        pairs = zip((reference or {}).get(name, ()), (candidate or {}).get(name, ()), strict=False)
        ratios = [b / a for a, b in pairs if a and b is not None]
        if not ratios:
            continue
        ratio = median(ratios)
        if limit.most is not None and ratio > limit.most:
            return 1
        if limit.least is not None and ratio < limit.least:
            return 1
    return 0
