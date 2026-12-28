"""Give background work as many slots as the live traffic leaves room for."""

from velopt.concurrency.yield_to_foreground.optimized import ForegroundAware

__all__ = ["ForegroundAware"]
