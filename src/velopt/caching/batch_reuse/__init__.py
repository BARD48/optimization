"""Compute only those items of a batch that are new, each of them once."""

from velopt.caching.batch_reuse.optimized import compute_missing

__all__ = ["compute_missing"]
