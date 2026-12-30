"""Compare an optimised function with the one it replaces, on inputs nobody thought of."""

from velopt.measurement.differential_test.optimized import (
    Difference,
    Outcome,
    compare_functions,
)

__all__ = ["Difference", "Outcome", "compare_functions"]
