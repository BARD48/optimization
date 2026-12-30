"""Mark the few rows that are different, instead of indexing a flag that is nearly always true."""

from velopt.database.inverse_marker.optimized import MinorityFlag

__all__ = ["MinorityFlag"]
