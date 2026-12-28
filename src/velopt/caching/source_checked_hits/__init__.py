"""Share cached results between callers, and check for each hit that this caller may have it."""

from velopt.caching.source_checked_hits.optimized import GuardedCache, SourceReads

__all__ = ["GuardedCache", "SourceReads"]
