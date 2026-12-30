"""Write a PNG from raw pixels in compiled code, without the interpreter lock."""

from velopt.native.direct_png.optimized import PngError, encode_png_native

__all__ = ["PngError", "encode_png_native"]
