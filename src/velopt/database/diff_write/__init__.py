"""Bring the child rows of a parent to a wanted state by writing only the differences."""

from velopt.database.diff_write.optimized import Changes, sync_children

__all__ = ["Changes", "sync_children"]
