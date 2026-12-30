"""Fold, split and compile a query once, then score it against many texts."""

from velopt.indexing.prepared_query.optimized import (
    ItemFeatures,
    MatchScore,
    Prepared,
    prepare_item,
    score_all,
)

__all__ = ["ItemFeatures", "MatchScore", "Prepared", "prepare_item", "score_all"]
