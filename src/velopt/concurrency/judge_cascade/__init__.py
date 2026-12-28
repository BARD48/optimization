"""Ask the expensive judge only what nothing cheaper can decide."""

from velopt.concurrency.judge_cascade.optimized import Cascade, StageCounts

__all__ = ["Cascade", "StageCounts"]
