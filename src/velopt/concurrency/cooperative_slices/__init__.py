"""A long loop that gives way to other tasks whenever its time budget is used up."""

from velopt.concurrency.cooperative_slices.optimized import sliced

__all__ = ["sliced"]
