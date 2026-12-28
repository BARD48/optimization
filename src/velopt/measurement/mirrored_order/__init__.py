"""Compare variants in a mirrored order (A B B A), so that a steady drift hurts both alike."""

from velopt.measurement.mirrored_order.optimized import Comparison, compare, mirrored

__all__ = ["Comparison", "compare", "mirrored"]
