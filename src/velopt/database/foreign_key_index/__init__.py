"""Find foreign keys whose child column has no usable index, and create the missing ones."""

from velopt.database.foreign_key_index.optimized import (
    MissingIndex,
    ensure_reference_indexes,
    missing_reference_indexes,
)

__all__ = ["MissingIndex", "ensure_reference_indexes", "missing_reference_indexes"]
