"""A queue of unique work in which an entry that somebody waits for overtakes the bulk."""

from velopt.concurrency.promote_awaited.optimized import PromotingQueue

__all__ = ["PromotingQueue"]
