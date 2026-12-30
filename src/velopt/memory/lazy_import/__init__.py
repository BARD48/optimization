"""Import a large library when it is first used, not when the program starts."""

from velopt.memory.lazy_import.optimized import LazyModule, MissingModule, lazy_import

__all__ = ["LazyModule", "MissingModule", "lazy_import"]
