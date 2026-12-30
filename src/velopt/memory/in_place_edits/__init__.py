"""Run many editing steps on one table that belongs to you, instead of on a copy for each step."""

from velopt.memory.in_place_edits.optimized import AlreadyHandedOver, Owned, apply_edits

__all__ = ["AlreadyHandedOver", "Owned", "apply_edits"]
