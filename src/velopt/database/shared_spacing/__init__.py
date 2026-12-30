"""Hand out send times with a minimum distance to all processes from one row in a database."""

from velopt.database.shared_spacing.optimized import Slot, claim_slot, create_slots

__all__ = ["Slot", "claim_slot", "create_slots"]
