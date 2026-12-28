"""Send calls that would wait too long for the preferred way over another one."""

from velopt.concurrency.overflow_route.optimized import OverflowRoute, RouteCounts

__all__ = ["OverflowRoute", "RouteCounts"]
