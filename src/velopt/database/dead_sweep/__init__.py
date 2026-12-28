"""The first dead connection of a pool triggers one shared check of all idle ones."""

from velopt.database.dead_sweep.optimized import SweepingPool

__all__ = ["SweepingPool"]
