"""Write a status when it changed or when the last write is old, not at every tick."""

from velopt.database.status_on_change.optimized import StatusWriter, is_silent

__all__ = ["StatusWriter", "is_silent"]
