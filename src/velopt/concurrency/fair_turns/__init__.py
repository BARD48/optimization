"""A queue that serves tenants in turns, so that a busy one cannot occupy it."""

from velopt.concurrency.fair_turns.optimized import FairQueue

__all__ = ["FairQueue"]
