"""Check small inputs in one go and large ones as a stream, with the same verdict."""

from velopt.serialization.size_switched_check.optimized import LinesVerdict, check_lines

__all__ = ["LinesVerdict", "check_lines"]
