"""Take a table's indexes away for a large load and build them again in the same transaction."""

from velopt.database.index_after_load.optimized import NotUnique, load_then_index

__all__ = ["NotUnique", "load_then_index"]
