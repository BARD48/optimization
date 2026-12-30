"""Let the garbage collector run less often while many objects are built, then as before."""

from experiments.memory.collector_tuning.optimized import tuned_collector

__all__ = ["tuned_collector"]
