"""Hand a large input over, so that it is gone before a long wait begins."""

from velopt.memory.drop_input_early.optimized import AlreadyTaken, Handoff

__all__ = ["AlreadyTaken", "Handoff"]
