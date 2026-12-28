"""Pick a zlib level from a trial on a few rows, by bytes saved per second of work."""

from velopt.imaging.compression_level.optimized import (
    Trial,
    choose_level,
    pick_level,
    sample_rows,
)

__all__ = ["Trial", "choose_level", "pick_level", "sample_rows"]
