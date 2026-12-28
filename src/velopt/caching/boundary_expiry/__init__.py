"""Cached answers that end at the next instant at which one of their dependencies changes."""

from velopt.caching.boundary_expiry.optimized import BoundaryCache, Ends, expires_at

__all__ = ["BoundaryCache", "Ends", "expires_at"]
