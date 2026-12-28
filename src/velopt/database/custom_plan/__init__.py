"""Choose per call whether PostgreSQL plans a prepared query for its values."""

from velopt.database.custom_plan.optimized import run_with_plan

__all__ = ["run_with_plan"]
