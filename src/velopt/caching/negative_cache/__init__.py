"""A cache that also remembers, for a shorter time, what does not exist."""

from velopt.caching.negative_cache.optimized import Absent, NegativeCache

__all__ = ["Absent", "NegativeCache"]
