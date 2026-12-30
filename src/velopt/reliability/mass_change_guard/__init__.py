"""Hold back a deletion that is suspiciously large until somebody confirms it."""

from velopt.reliability.mass_change_guard.optimized import (
    DeletionDecision,
    DeletionPolicy,
    guard_deletions,
)

__all__ = ["DeletionDecision", "DeletionPolicy", "guard_deletions"]
