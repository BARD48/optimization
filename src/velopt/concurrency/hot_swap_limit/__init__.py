"""A concurrency limit that can be changed while work is running."""

from velopt.concurrency.hot_swap_limit.optimized import SwappableLimit

__all__ = ["SwappableLimit"]
