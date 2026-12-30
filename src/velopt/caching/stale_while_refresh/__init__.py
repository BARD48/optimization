"""A value that is refreshed in the background while the old one is still served."""

from velopt.caching.stale_while_refresh.optimized import RefreshingValue

__all__ = ["RefreshingValue"]
