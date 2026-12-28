"""``sys.getsizeof`` against the tracer, for a call that keeps a known number of bytes."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.allocation_profile import baseline, optimized

BLOCK = 1000


@dataclass(frozen=True)
class Finding:
    rows: int
    claimed: int
    truth: int


def _build(rows: int) -> Callable[[], list[bytearray]]:
    return lambda: [bytearray(BLOCK) for _ in range(rows)]


def _truth(result: list[bytearray]) -> int:
    """The list and every block in it; nothing is shared, so the sizes may be added up."""
    return sys.getsizeof(result) + sum(map(sys.getsizeof, result))


def _size_of_the_result(rows: int) -> Finding:
    result, claimed = baseline.allocation_report(_build(rows))
    return Finding(len(result), claimed, _truth(result))


def _traced(rows: int) -> Finding:
    report = optimized.allocation_report(_build(rows))
    return Finding(len(report.result), report.retained, _truth(report.result))


def _error(finding: Finding) -> Mapping[str, float]:
    return {"error_pct": round(100 * abs(finding.claimed - finding.truth) / finding.truth, 1)}


SUITE = Suite(
    technique="measurement.allocation_profile",
    variants=(Variant("getsizeof", _size_of_the_result), Variant("traced", _traced)),
    datasets={"small": lambda: 1_000, "medium": lambda: 10_000, "large": lambda: 20_000},
    equivalent=lambda a, b: a.rows == b.rows and a.truth == b.truth,
    observe=_error,
    time_is_secondary=True,
    notes="error_pct: distance to the bytes really kept; tracing slows the call it looks at",
)
