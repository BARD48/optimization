"""String similarity search that rejects hopeless pairs by cheap upper bounds."""

from velopt.indexing.bound_cascade.optimized import (
    BestMatch,
    SimilarPairs,
    best_match,
    similar_pairs,
)

__all__ = ["BestMatch", "SimilarPairs", "best_match", "similar_pairs"]
