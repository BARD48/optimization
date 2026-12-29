"""Suspend running output on a weak signal and cancel it only when a judge confirms."""

from velopt.concurrency.suspend_then_judge.optimized import SuspendCounts, SuspendThenJudge

__all__ = ["SuspendCounts", "SuspendThenJudge"]
