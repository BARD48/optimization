"""Join large, safe strings such as base64 into a JSON document without escaping them."""

from velopt.serialization.prepared_parts.optimized import Prepared, join_document

__all__ = ["Prepared", "join_document"]
