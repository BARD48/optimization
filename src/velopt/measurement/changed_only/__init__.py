"""Judge a late step by the outputs it changed, not by all of them."""

from velopt.measurement.changed_only.optimized import ChangedComparison, compare_changed

__all__ = ["ChangedComparison", "compare_changed"]
