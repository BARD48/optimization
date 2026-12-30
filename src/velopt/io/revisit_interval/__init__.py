"""Visit each page as often as it changes: longer pauses while it stays the same, shorter after."""

from velopt.io.revisit_interval.optimized import RevisitPlanner, Visit

__all__ = ["RevisitPlanner", "Visit"]
