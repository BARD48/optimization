"""Let a pool open more connections than its size while somebody waits."""

from experiments.database.larger_pool.optimized import OverflowPool

__all__ = ["OverflowPool"]
