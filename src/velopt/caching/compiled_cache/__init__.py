"""Compile a pattern, schema or template once per content, and remember the invalid ones too."""

from velopt.caching.compiled_cache.optimized import CompiledCache

__all__ = ["CompiledCache"]
