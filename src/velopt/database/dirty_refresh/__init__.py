"""Refresh derived data only after a change, and in one process at a time."""

from velopt.database.dirty_refresh.optimized import RefreshGate

__all__ = ["RefreshGate"]
