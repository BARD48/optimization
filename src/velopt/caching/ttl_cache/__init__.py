"""A cache bounded by number of entries and by age, safe to use from several threads."""

from velopt.caching.ttl_cache.optimized import TTLCache

__all__ = ["TTLCache"]
