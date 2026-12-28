"""Fetch each parent once and let its children share it, instead of repeating it on every row."""

from velopt.database.parent_once.optimized import children_with_parents

__all__ = ["children_with_parents"]
