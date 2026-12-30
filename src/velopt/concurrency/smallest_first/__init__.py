"""A queue that serves small jobs first and still lets no big one wait for ever."""

from velopt.concurrency.smallest_first.optimized import AgingQueue

__all__ = ["AgingQueue"]
