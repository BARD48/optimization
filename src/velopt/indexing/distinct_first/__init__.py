"""Tally raw values first, then transform each different one a single time."""

from velopt.indexing.distinct_first.optimized import transform_counts

__all__ = ["transform_counts"]
