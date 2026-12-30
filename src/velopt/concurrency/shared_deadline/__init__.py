"""One deadline that all steps of a request share, on a monotonic clock."""

from velopt.concurrency.shared_deadline.optimized import Deadline, DeadlineExceeded

__all__ = ["Deadline", "DeadlineExceeded"]
