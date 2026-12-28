"""Load popular cache entries again before they end, while there is nothing else to do."""

from velopt.caching.idle_refresh.optimized import IdleRefresher

__all__ = ["IdleRefresher"]
