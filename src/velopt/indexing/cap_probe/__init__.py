"""Fetch one key more than the cap first, and score only if the cap holds."""

from velopt.indexing.cap_probe.optimized import CappedMatches, matches_or_overflow

__all__ = ["CappedMatches", "matches_or_overflow"]
