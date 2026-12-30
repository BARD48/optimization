"""Count every end of a job once, with the reason why it ended."""

from velopt.concurrency.effect_reason.optimized import CancelReason, JobCancelled, JobEnds

__all__ = ["CancelReason", "JobCancelled", "JobEnds"]
