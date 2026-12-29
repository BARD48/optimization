"""Encode in several ways and give up each way as soon as it cannot be the smallest."""

from velopt.serialization.abandon_larger.optimized import Smallest, compressed, smallest

__all__ = ["Smallest", "compressed", "smallest"]
