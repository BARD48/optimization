"""Walk a ranking and ask for each row whether it may be seen, until enough are found."""

from velopt.database.membership_probe.optimized import visible_top

__all__ = ["visible_top"]
