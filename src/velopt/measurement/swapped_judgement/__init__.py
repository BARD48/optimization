"""Judge each pair in both orders; a side wins only when both verdicts name it."""

from velopt.measurement.swapped_judgement.optimized import (
    JudgeTally,
    PairVerdict,
    judge_pair,
    judge_pairs,
)

__all__ = ["JudgeTally", "PairVerdict", "judge_pair", "judge_pairs"]
