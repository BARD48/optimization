"""Fetch one address per content: bring addresses to one form, learn which parameters are idle."""

from velopt.io.duplicate_addresses.optimized import (
    Learned,
    PatternWatch,
    canonical,
    fetch_distinct,
)

__all__ = ["Learned", "PatternWatch", "canonical", "fetch_distinct"]
