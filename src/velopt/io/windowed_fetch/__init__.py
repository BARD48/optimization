"""Read many objects from a slow store a few at a time, and hand them out in order."""

from velopt.io.windowed_fetch.optimized import Item, fetch_ordered

__all__ = ["Item", "fetch_ordered"]
