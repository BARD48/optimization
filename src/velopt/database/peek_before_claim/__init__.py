"""Ask whether there is work with a cheap read, and claim only when there is."""

from velopt.database.peek_before_claim.optimized import PollingClaimer

__all__ = ["PollingClaimer"]
