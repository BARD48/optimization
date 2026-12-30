"""The same best k each time, although the source orders by score alone."""

from velopt.indexing.boundary_ties.optimized import StableTop, top_k_with_ties

__all__ = ["StableTop", "top_k_with_ties"]
