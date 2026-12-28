"""Decode the first JSON object or array that stands in a text."""

from velopt.serialization.first_json_value.optimized import (
    JsonSearchError,
    TruncatedJson,
    first_json_value,
)

__all__ = ["JsonSearchError", "TruncatedJson", "first_json_value"]
