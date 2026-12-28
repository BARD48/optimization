"""Give the places of an expensive stage to different texts, not to copies of one."""

from velopt.indexing.collapse_duplicates.optimized import DistinctText, distinct_first_k

__all__ = ["DistinctText", "distinct_first_k"]
