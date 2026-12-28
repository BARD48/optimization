"""Widen a ranked search step by step until enough results pass a filter."""

from velopt.indexing.widening_fetch.optimized import Matching, first_k_matching

__all__ = ["Matching", "first_k_matching"]
