"""Cache keys that cannot collide and cannot forget whose value it is."""

from velopt.caching.scoped_keys.optimized import NoScope, ScopedCache, scoped_key

__all__ = ["NoScope", "ScopedCache", "scoped_key"]
