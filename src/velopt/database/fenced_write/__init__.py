"""Write only while the job's advisory lock is still held, checked inside the transaction."""

from velopt.database.fenced_write.optimized import LockLost, fenced

__all__ = ["LockLost", "fenced"]
