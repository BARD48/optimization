"""Keep the best k items of a stream in a small heap instead of sorting them all."""

from velopt.indexing.top_k_heap.optimized import top_k

__all__ = ["top_k"]
