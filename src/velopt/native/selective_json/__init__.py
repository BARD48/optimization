"""Read one member of a large JSON document with a native scan, or with Python without one."""

from velopt.native.selective_json.optimized import FieldError, extract_field, native_available

__all__ = ["FieldError", "extract_field", "native_available"]
