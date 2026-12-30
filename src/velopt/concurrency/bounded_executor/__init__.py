"""A thread pool that limits how much work may wait, not only how much runs."""

from velopt.concurrency.bounded_executor.optimized import BoundedExecutor, Busy

__all__ = ["BoundedExecutor", "Busy"]
