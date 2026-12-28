"""An end for statements that run away, for each role as long as its work needs."""

from velopt.database.role_time_limits.optimized import (
    TimeLimitMissing,
    limit_role,
    verify_time_limit,
)

__all__ = ["TimeLimitMissing", "limit_role", "verify_time_limit"]
