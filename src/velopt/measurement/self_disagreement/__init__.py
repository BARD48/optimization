"""Compare two versions of a system whose outputs differ from one run to the next."""

from velopt.measurement.self_disagreement.optimized import (
    EquivalenceReport,
    Observable,
    ObservableResult,
    Violation,
    compare_versions,
    same_order,
    same_set,
    same_value,
    within,
)

__all__ = [
    "EquivalenceReport",
    "Observable",
    "ObservableResult",
    "Violation",
    "compare_versions",
    "same_order",
    "same_set",
    "same_value",
    "within",
]
