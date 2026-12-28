"""A shared table whose lock is not held while a missing value is computed."""

from velopt.concurrency.narrow_lock.optimized import KeyedStore

__all__ = ["KeyedStore"]
