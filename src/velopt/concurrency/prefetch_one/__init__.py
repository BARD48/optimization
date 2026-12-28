"""Prepare the next item while the current one is used, and no more than that."""

from velopt.concurrency.prefetch_one.optimized import Prefetcher, prefetch

__all__ = ["Prefetcher", "prefetch"]
