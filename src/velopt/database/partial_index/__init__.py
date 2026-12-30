"""Index only the rare rows a query looks for, and refuse to do so when they are not rare."""

from velopt.database.partial_index.optimized import (
    NotSelective,
    PartialIndex,
    ensure_partial_index,
)

__all__ = ["NotSelective", "PartialIndex", "ensure_partial_index"]
