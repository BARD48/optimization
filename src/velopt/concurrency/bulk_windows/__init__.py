"""Allowed hours for bulk work, with a pause and an urgent override that ends by itself."""

from velopt.concurrency.bulk_windows.optimized import BulkSchedule, BulkWindow

__all__ = ["BulkSchedule", "BulkWindow"]
