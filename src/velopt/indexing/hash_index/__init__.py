"""Look records up by key through a dictionary of positions instead of a full scan."""

from velopt.indexing.hash_index.optimized import RecordIndex, UnhashableKey

__all__ = ["RecordIndex", "UnhashableKey"]
