"""Search the parts of a request cheaply, and score the merged candidates once."""

from velopt.indexing.merge_then_final.optimized import CombinedHits, search_parts

__all__ = ["CombinedHits", "search_parts"]
