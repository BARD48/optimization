"""Split a text that is too large for the next step, at the best border there is."""

from velopt.serialization.split_units.optimized import split_bounded

__all__ = ["split_bounded"]
