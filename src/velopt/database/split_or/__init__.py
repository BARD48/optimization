"""Turn an OR across two columns into two sorted index lookups that are merged."""

from velopt.database.split_or.optimized import either_column

__all__ = ["either_column"]
