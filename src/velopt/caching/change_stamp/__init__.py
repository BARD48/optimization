"""Learn from a few small columns that nothing has changed, instead of reading everything."""

from velopt.caching.change_stamp.optimized import StampedValue, UncoveredColumn, stamp_of

__all__ = ["StampedValue", "UncoveredColumn", "stamp_of"]
