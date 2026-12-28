"""Share one computation between callers without sharing the cancellation of one of them."""

from velopt.concurrency.follower_recompute.optimized import guarded_shared

__all__ = ["guarded_shared"]
