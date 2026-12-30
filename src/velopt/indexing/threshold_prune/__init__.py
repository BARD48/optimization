"""Stop scoring an item once it cannot reach the threshold any more."""

from velopt.indexing.threshold_prune.optimized import (
    BoundError,
    Scored,
    ScorePart,
    score_above,
)

__all__ = ["BoundError", "ScorePart", "Scored", "score_above"]
