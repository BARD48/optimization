"""Close a family of addresses when it stops bringing new contents, and probe it now and then."""

from velopt.concurrency.distinct_yield.optimized import DistinctYield, YieldVerdict

__all__ = ["DistinctYield", "YieldVerdict"]
