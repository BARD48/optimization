"""Change a table without letting everybody queue behind the change."""

from velopt.database.bounded_lock_wait.optimized import SchemaBusy, change_schema

__all__ = ["SchemaBusy", "change_schema"]
