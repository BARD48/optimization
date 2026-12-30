"""Spread periodic work evenly over its period, each item at a fixed place."""

from velopt.reliability.stable_spread.optimized import next_run, spread_offset

__all__ = ["next_run", "spread_offset"]
