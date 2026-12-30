"""Scores and an order that do not depend on the sequence in which floats were added."""

from velopt.indexing.stable_scores.optimized import rank_key, stable_sum

__all__ = ["rank_key", "stable_sum"]
