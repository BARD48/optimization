"""Share a result only after several different callers have asked for it."""

from velopt.caching.distinct_requesters.optimized import AdmitAfterDistinct

__all__ = ["AdmitAfterDistinct"]
