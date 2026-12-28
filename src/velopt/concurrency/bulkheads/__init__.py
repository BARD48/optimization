"""Slots for each dependency under one total, so that a slow one cannot take them all."""

from velopt.concurrency.bulkheads.optimized import Bulkheads, TooManyDependencies

__all__ = ["Bulkheads", "TooManyDependencies"]
