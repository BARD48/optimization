"""Compare two copies of a table by digests of key ranges, and look only where they differ."""

from velopt.database.rows_digest.optimized import (
    Differences,
    RangeDigest,
    compare_tables,
    range_starts,
    table_digest,
)

__all__ = ["Differences", "RangeDigest", "compare_tables", "range_starts", "table_digest"]
