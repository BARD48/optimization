"""The age of the item that has waited longest, which tells a stuck queue from a busy one."""

from velopt.measurement.oldest_waiting.optimized import OldestWaiting

__all__ = ["OldestWaiting"]
