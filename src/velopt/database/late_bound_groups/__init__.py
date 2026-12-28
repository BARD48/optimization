"""Records name groups; the caller's groups are resolved when somebody asks."""

from velopt.database.late_bound_groups.optimized import GroupResolver, TooManyGroups, may_see

__all__ = ["GroupResolver", "TooManyGroups", "may_see"]
