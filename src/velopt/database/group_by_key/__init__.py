"""Group child rows by the parent's key alone, and join the wide columns afterwards."""

from velopt.database.group_by_key.optimized import aggregated_query, aggregated_rows

__all__ = ["aggregated_query", "aggregated_rows"]
