"""EXPERIMENT: candidates from the strictest match first. Bounded, and may lose results."""

from experiments.indexing.strict_first_tiers.optimized import StrictFirstIndex, TierHits

__all__ = ["StrictFirstIndex", "TierHits"]
