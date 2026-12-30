"""Follow a source by time with an overlap, so that late items are neither lost nor repeated."""

from velopt.io.overlap_window.optimized import CursorWindow, OverlapCursor

__all__ = ["CursorWindow", "OverlapCursor"]
