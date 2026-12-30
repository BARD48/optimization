"""Load rows into a table that may be lost, then move them into the live one in batches."""

from velopt.database.disposable_staging.optimized import StagedLoad, load_through_staging

__all__ = ["StagedLoad", "load_through_staging"]
