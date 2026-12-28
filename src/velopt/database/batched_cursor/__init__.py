"""Walk a large result in batches from one cursor, instead of holding all of it."""

from velopt.database.batched_cursor.optimized import iter_batches

__all__ = ["iter_batches"]
