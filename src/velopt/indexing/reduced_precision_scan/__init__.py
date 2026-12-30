"""Scan small rounded copies of vectors first, then let exact values decide."""

from velopt.indexing.reduced_precision_scan.optimized import NarrowIndex, exact_dot

__all__ = ["NarrowIndex", "exact_dot"]
