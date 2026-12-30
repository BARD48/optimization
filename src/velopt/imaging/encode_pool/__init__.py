"""Encode images in a few threads, in order, with a fixed number of raw images in memory."""

from velopt.imaging.encode_pool.optimized import BoundedEncoder

__all__ = ["BoundedEncoder"]
