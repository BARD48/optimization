"""One expensive job for many events: it runs once per key and window, after the events."""

from velopt.concurrency.debounced_job.optimized import DebouncedJob

__all__ = ["DebouncedJob"]
