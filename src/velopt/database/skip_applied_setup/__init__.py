"""Run the setup statements only when the database is not already as they would make it."""

from velopt.database.skip_applied_setup.optimized import (
    Always,
    Applied,
    SchemaDrift,
    ensure_schema,
)

__all__ = ["Always", "Applied", "SchemaDrift", "ensure_schema"]
