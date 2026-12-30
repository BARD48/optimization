"""Hand compiled code a whole batch of rows in one call instead of calling it for each row."""

from velopt.native.coarse_call.optimized import dot_each, dot_many

__all__ = ["dot_each", "dot_many"]
