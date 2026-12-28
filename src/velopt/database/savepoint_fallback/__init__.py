"""Try the fast way inside a savepoint and take the slow one in the same transaction."""

from velopt.database.savepoint_fallback.optimized import with_fallback

__all__ = ["with_fallback"]
