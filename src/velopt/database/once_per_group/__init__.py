"""Call a costly SQL function once per parent instead of once per child."""

from velopt.database.once_per_group.optimized import per_group_function

__all__ = ["per_group_function"]
