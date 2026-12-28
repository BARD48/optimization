"""One thread that runs every call to a library which is not thread-safe, and cleans up after it."""

from velopt.concurrency.dedicated_thread.optimized import OwnerThread

__all__ = ["OwnerThread"]
