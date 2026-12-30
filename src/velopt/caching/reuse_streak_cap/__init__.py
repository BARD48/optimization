"""Stop deriving from derived results after a number of reuses and start again from the source."""

from velopt.caching.reuse_streak_cap.optimized import ReuseChain, Reused

__all__ = ["ReuseChain", "Reused"]
