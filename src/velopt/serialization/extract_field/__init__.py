"""Read one member of a large JSON object without building the numbers of the rest."""

from velopt.serialization.extract_field.optimized import FieldError, extract_field

__all__ = ["FieldError", "extract_field"]
