"""Update many rows, each with values of its own, by joining the table with a list of values."""

from velopt.database.bulk_update.optimized import Updated, update_many

__all__ = ["Updated", "update_many"]
