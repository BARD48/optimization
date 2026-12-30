"""Compare two rankings without calling another order of equal scores a difference."""

from velopt.measurement.tie_aware_equality.optimized import RankingMatch, same_ranking

__all__ = ["RankingMatch", "same_ranking"]
