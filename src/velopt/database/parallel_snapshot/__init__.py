"""Read several PostgreSQL tables at the same time and still see one moment."""

from velopt.database.parallel_snapshot.optimized import export_tables

__all__ = ["export_tables"]
