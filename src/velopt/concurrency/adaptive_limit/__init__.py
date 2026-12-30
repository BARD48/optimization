"""A concurrency limit that follows what the other side can take."""

from velopt.concurrency.adaptive_limit.optimized import AdaptiveLimit, LimitControl, Slot

__all__ = ["AdaptiveLimit", "LimitControl", "Slot"]
