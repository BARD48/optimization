"""Check a text while it streams, and hold back only the end that could still turn bad."""

from velopt.io.hold_back.optimized import ForbiddenText, HoldBack

__all__ = ["ForbiddenText", "HoldBack"]
