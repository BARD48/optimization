"""A cache key for a large request, made by streaming the fields that matter into a hash."""

from velopt.caching.streamed_key.optimized import UnknownField, digest_fields

__all__ = ["UnknownField", "digest_fields"]
