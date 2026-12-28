"""Failed files are kept for inspection, within limits on their number, bytes and age."""

from velopt.reliability.bounded_quarantine.optimized import Quarantine

__all__ = ["Quarantine"]
