"""A fair lock for each key in use, for threads and for tasks, without a growing table."""

from velopt.concurrency.keyed_lock.optimized import AsyncKeyedLock, KeyedLock

__all__ = ["AsyncKeyedLock", "KeyedLock"]
