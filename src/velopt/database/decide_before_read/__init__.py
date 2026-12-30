"""Test the condition that throws the rows away before reading them."""

from velopt.database.decide_before_read.optimized import first_disagreement, load_if_needed

__all__ = ["first_disagreement", "load_if_needed"]
