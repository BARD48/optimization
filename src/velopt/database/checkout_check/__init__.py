"""Check a pooled connection before use, but only when it was idle for a while."""

from velopt.database.checkout_check.optimized import CheckedPool

__all__ = ["CheckedPool"]
