"""Ranked retrieval that skips blocks of documents which cannot reach the best k."""

from velopt.indexing.block_max_topk.optimized import BlockMaxIndex, TopHits

__all__ = ["BlockMaxIndex", "TopHits"]
