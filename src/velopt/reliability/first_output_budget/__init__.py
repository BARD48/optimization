"""A budget of its own for the time and size a stream may use before its first useful output."""

from velopt.reliability.first_output_budget.optimized import OutputCut, first_within

__all__ = ["OutputCut", "first_within"]
