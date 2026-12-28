"""Pick the best rows of each group in the database and fetch only those."""

from velopt.database.rank_in_database.optimized import top_per_group

__all__ = ["top_per_group"]
