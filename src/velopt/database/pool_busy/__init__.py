"""Wait a limited time for a connection, and say whether the pool is full or the server is down."""

from velopt.database.pool_busy.optimized import Busy, Down, LastSuccess, acquire_or_busy

__all__ = ["Busy", "Down", "LastSuccess", "acquire_or_busy"]
