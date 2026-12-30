"""Insert many rows with one prepared statement in one transaction, all of them or none."""

from velopt.database.batch_insert.optimized import InsertError, insert_many

__all__ = ["InsertError", "insert_many"]
