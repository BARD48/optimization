"""Lock a purpose and a key by name, instead of the row that everybody shares."""

from velopt.database.purpose_locks.optimized import LockBusy, lock_number, named_lock

__all__ = ["LockBusy", "lock_number", "named_lock"]
