"""Collect data of unknown size: in memory while it is small, in a temporary file when it is not."""

from velopt.memory.spill_to_disk.optimized import SpillBuffer, SpillLimit

__all__ = ["SpillBuffer", "SpillLimit"]
