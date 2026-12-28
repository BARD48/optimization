"""Of several requests for the same thing, only the newest one counts."""

from velopt.concurrency.latest_only.optimized import LatestOnly

__all__ = ["LatestOnly"]
