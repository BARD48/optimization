"""EXPERIMENT: candidates from the rarest terms only. Quick, and may lose results."""

from experiments.indexing.rare_terms_first.optimized import RareFirstIndex, TieredHits

__all__ = ["RareFirstIndex", "TieredHits"]
