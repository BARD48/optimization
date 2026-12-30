"""Load many rows with COPY, in binary where the column types allow it."""

from velopt.database.bulk_copy.optimized import copy_rows

__all__ = ["copy_rows"]
