"""Write a PNG straight from a raw pixel buffer, without an image object in between."""

from velopt.imaging.direct_png.optimized import PngError, encode_png

__all__ = ["PngError", "encode_png"]
