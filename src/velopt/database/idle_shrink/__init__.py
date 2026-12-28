"""A pool that closes what a short period did not need."""

from velopt.database.idle_shrink.optimized import ShrinkingPool

__all__ = ["ShrinkingPool"]
