"""Delete many rows in batches, each in a short transaction of its own."""

from velopt.database.small_deletes.optimized import delete_in_batches

__all__ = ["delete_in_batches"]
