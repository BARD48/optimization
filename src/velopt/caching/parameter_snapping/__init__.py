"""Round a free parameter to one of a few values, so that a cache can find results again."""

from velopt.caching.parameter_snapping.optimized import snap

__all__ = ["snap"]
