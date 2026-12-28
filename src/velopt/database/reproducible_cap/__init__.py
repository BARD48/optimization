"""Take the first rows in an order that leaves no choice, so that every run returns the same."""

from velopt.database.reproducible_cap.optimized import NoUniqueKey, stable_limit

__all__ = ["NoUniqueKey", "stable_limit"]
