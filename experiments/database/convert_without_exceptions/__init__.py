"""Convert text to a type in PostgreSQL, with NULL for what cannot be converted."""

from experiments.database.convert_without_exceptions.optimized import create_converter

__all__ = ["create_converter"]
