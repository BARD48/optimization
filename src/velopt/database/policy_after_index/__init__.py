"""Search by index first and apply the row-level security condition to what was found."""

from velopt.database.policy_after_index.optimized import create_policy_search

__all__ = ["create_policy_search"]
