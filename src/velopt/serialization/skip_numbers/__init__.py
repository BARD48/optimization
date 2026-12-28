"""Decode a JSON document without converting numbers that nobody reads."""

from velopt.serialization.skip_numbers.optimized import loads_without_numbers

__all__ = ["loads_without_numbers"]
