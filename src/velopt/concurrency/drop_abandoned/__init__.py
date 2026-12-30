"""A queue whose entries leave together with the callers who asked for them."""

from velopt.concurrency.drop_abandoned.optimized import AbandonableQueue, Counts

__all__ = ["AbandonableQueue", "Counts"]
