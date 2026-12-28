"""Choose the newest rows by their narrow columns, then join and open only those."""

from velopt.database.choose_then_open.optimized import newest_with_details

__all__ = ["newest_with_details"]
