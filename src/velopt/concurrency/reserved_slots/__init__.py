"""Slots shared by urgent and background work, with a guaranteed share for each of them."""

from velopt.concurrency.reserved_slots.optimized import PriorityLimiter

__all__ = ["PriorityLimiter"]
