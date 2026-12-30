"""Put the parts of a request that never change first, so that its beginning can be reused."""

from velopt.caching.stable_prefix.optimized import Part, common_prefix, encode_parts, order_parts

__all__ = ["Part", "common_prefix", "encode_parts", "order_parts"]
