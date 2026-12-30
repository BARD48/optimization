"""Take and give back a resource without losing it when the task is cancelled in between."""

from velopt.concurrency.shielded_acquire.optimized import acquire_safely

__all__ = ["acquire_safely"]
