"""Write a row only when the new values differ from the stored ones."""

from velopt.database.skip_noop_update.optimized import update_changed

__all__ = ["update_changed"]
