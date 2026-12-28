"""Judge a job by what drives its cost and not by the size of its input, and learn from outcomes."""

from velopt.concurrency.cost_estimate.optimized import CostModel, Estimate

__all__ = ["CostModel", "Estimate"]
