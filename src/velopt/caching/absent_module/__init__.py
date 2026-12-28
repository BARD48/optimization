"""Search for a missing optional module once per process, not at each call."""

from velopt.caching.absent_module.optimized import optional_import, remember_absent

__all__ = ["optional_import", "remember_absent"]
