"""Try a fast route first and fall back on the same input, without doing anything twice."""

from velopt.native.decline_to_python.optimized import NativeFirst, native_function

__all__ = ["NativeFirst", "native_function"]
