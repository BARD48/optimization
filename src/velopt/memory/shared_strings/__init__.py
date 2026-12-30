"""Keep one object for equal strings, in a table that is bounded and can be dropped."""

from velopt.memory.shared_strings.optimized import StringPool

__all__ = ["StringPool"]
